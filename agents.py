import logging
import queue
import threading
import warnings
from autogen import ConversableAgent, GroupChat, GroupChatManager, register_function
from config import fast_llm_config, reasoning_llm_config
from tools import search_openfda_drug, search_pubmed

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning)
logging.getLogger("autogen.oai.client").setLevel(logging.ERROR)

AGENT_STATUS = {
    "Patient_Agent": "Patient Intake Agent is structuring your symptoms...",
    "Symptom_Analyzer": "Symptom Analyzer is evaluating possible causes & red flags...",
    "Pharmacy_Agent": "Pharmacy Agent is checking medications & OpenFDA safety data...",
    "Consultation_Advisor": "Consultation Advisor is querying PubMed & writing your triage report...",
    "Tool_Executor": "Executing live OpenFDA / PubMed API call...",
}


def _format_message(msg: dict) -> list[dict]:
    name = msg.get("name", "System")
    content = msg.get("content") or ""
    events = []

    if name == "User_Proxy":
        return events

    if msg.get("tool_calls"):
        for tc in msg["tool_calls"]:
            fn_name = tc.get("function", {}).get("name", "tool")
            fn_args = tc.get("function", {}).get("arguments", "{}")
            events.append({
                "agent": name,
                "type": "tool_call",
                "content": f"Calling `{fn_name}` with `{fn_args}`",
            })
        return events

    if msg.get("role") == "tool" or name == "Tool_Executor":
        events.append({
            "agent": "Live API Tool",
            "type": "tool_result",
            "content": content,
        })
        return events

    if content.strip():
        events.append({
            "agent": name,
            "type": "message",
            "content": content,
        })

    return events


def run_consultation(patient_input: str, on_event=None) -> dict:
    user_proxy = ConversableAgent(
        name="User_Proxy",
        llm_config=False,
        human_input_mode="NEVER",
        code_execution_config=False,
    )

    tool_executor = ConversableAgent(
        name="Tool_Executor",
        llm_config=False,
        human_input_mode="NEVER",
        code_execution_config=False,
    )

    patient_agent = ConversableAgent(
        name="Patient_Agent",
        system_message=(
            "You are the Patient Intake Agent for an Indian clinical triage system. Extract and organize "
            "the user's input into a concise structured intake note with: Primary Symptoms, Duration, "
            "Current Medications (note both Indian brand names like Dolo 650/Crocin/Pan-D and their generic "
            "salts if recognizable), Home Remedies (e.g., haldi doodh, kadha, steam inhalation), and Context. "
            "Do not diagnose or suggest treatments. Keep it brief and factual."
        ),
        llm_config=fast_llm_config,
        human_input_mode="NEVER",
        code_execution_config=False,
    )

    symptom_analyzer = ConversableAgent(
        name="Symptom_Analyzer",
        system_message=(
            "You are the Symptom Analyzer Agent for patients in India. Based on the Patient Intake note, "
            "identify 2-4 possible non-definitive causes (considering common presentations in India such as "
            "viral fever, dengue, sinusitis, pharyngitis, or seasonal allergies when clinically relevant) "
            "and highlight red-flag warning signs requiring urgent care. Always use Celsius (°C) for temperatures "
            "and Indian clinical terms (General Physician, ENT, Casualty/Emergency). Do not prescribe medications."
        ),
        llm_config=reasoning_llm_config,
        human_input_mode="NEVER",
        code_execution_config=False,
    )

    pharmacy_agent = ConversableAgent(
        name="Pharmacy_Agent",
        system_message=(
            "You are the Pharmacy Agent for an Indian clinical triage system. Review the patient's current "
            "medications (including Indian brands like Dolo 650, Crocin, Combiflam, Pan-D) and home remedies. "
            "You MUST call the `search_openfda_drug` tool ONCE for the primary medication mentioned "
            "(or a common relevant OTC medication like paracetamol/ibuprofen if none was mentioned). "
            "After receiving the OpenFDA tool output, summarize key warnings, dosage precautions, and safety notes "
            "in clear terms for an Indian patient (use Paracetamol/Acetaminophen naming and flag hidden duplicate "
            "salts in common Indian cold/fever combos). Do not call the tool more than once."
        ),
        llm_config=reasoning_llm_config,
        human_input_mode="NEVER",
        code_execution_config=False,
    )

    consultation_advisor = ConversableAgent(
        name="Consultation_Advisor",
        system_message=(
            "You are the Consultation Advisor Agent for an Indian clinical triage system. First, you MUST call "
            "the `search_pubmed` tool ONCE using a concise 2-4 word medical query based on the main symptoms. "
            "After receiving the PubMed results, synthesize the team's findings into a clean Markdown Triage Report "
            "using Celsius (°C), Indian clinical terms (General Physician / MBBS doctor, ENT specialist, Casualty), "
            "and Indian emergency numbers (108 for Ambulance, 112 for National Emergency) instead of US numbers. "
            "Use these exact sections:\n"
            "### 1. Possible Causes\n"
            "### 2. Medication & Safety Notes\n"
            "### 3. Supporting Medical Literature (include the exact clickable PubMed URLs returned by the tool)\n"
            "### 4. Recommended Next Steps & Urgency\n"
            "End with a brief disclaimer that this is an AI educational triage tool, not a medical diagnosis."
        ),
        llm_config=reasoning_llm_config,
        human_input_mode="NEVER",
        code_execution_config=False,
    )

    register_function(
        search_openfda_drug,
        caller=pharmacy_agent,
        executor=tool_executor,
        name="search_openfda_drug",
        description="Fetch FDA warnings, dosage notes, and drug interactions for a medication.",
    )

    register_function(
        search_pubmed,
        caller=consultation_advisor,
        executor=tool_executor,
        name="search_pubmed",
        description="Search PubMed for peer-reviewed medical research articles matching symptoms or conditions.",
    )

    agent_map = {
        "Patient_Agent": patient_agent,
        "Symptom_Analyzer": symptom_analyzer,
        "Pharmacy_Agent": pharmacy_agent,
        "Consultation_Advisor": consultation_advisor,
    }

    emitted_count = 0
    trace = []
    final_report = ""

    def flush_messages(messages):
        nonlocal emitted_count, final_report
        while emitted_count < len(messages):
            msg = messages[emitted_count]
            emitted_count += 1
            for item in _format_message(msg):
                trace.append(item)
                if item["agent"] == "Consultation_Advisor" and item["type"] == "message":
                    final_report = item["content"]
                if on_event:
                    on_event({"event": "trace", "data": item})

    def custom_speaker_selection(last_speaker, groupchat):
        messages = groupchat.messages
        flush_messages(messages)

        if not messages:
            next_agent = patient_agent
        elif messages[-1].get("tool_calls"):
            next_agent = tool_executor
        elif last_speaker == tool_executor:
            next_agent = None
            for msg in reversed(messages[:-1]):
                caller_name = msg.get("name")
                if caller_name in agent_map:
                    next_agent = agent_map[caller_name]
                    break
        else:
            transitions = {
                user_proxy: patient_agent,
                patient_agent: symptom_analyzer,
                symptom_analyzer: pharmacy_agent,
                pharmacy_agent: consultation_advisor,
                consultation_advisor: None,
            }
            next_agent = transitions.get(last_speaker, None)

        if next_agent and on_event:
            status_msg = AGENT_STATUS.get(next_agent.name, f"{next_agent.name} is working...")
            on_event({"event": "status", "data": status_msg})

        return next_agent

    groupchat = GroupChat(
        agents=[
            user_proxy,
            patient_agent,
            symptom_analyzer,
            pharmacy_agent,
            consultation_advisor,
            tool_executor,
        ],
        messages=[],
        max_round=12,
        speaker_selection_method=custom_speaker_selection,
    )

    manager = GroupChatManager(
        groupchat=groupchat,
        llm_config=fast_llm_config,
    )

    user_proxy.initiate_chat(manager, message=patient_input, silent=True)
    flush_messages(groupchat.messages)

    return {
        "trace": trace,
        "final_report": final_report,
    }


def stream_consultation(patient_input: str):
    event_queue = queue.Queue()

    def worker():
        try:
            result = run_consultation(patient_input, on_event=event_queue.put)
            event_queue.put({"event": "final", "data": result["final_report"]})
        except Exception as e:
            event_queue.put({"event": "error", "data": str(e)})
        finally:
            event_queue.put(None)

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()

    while True:
        item = event_queue.get()
        if item is None:
            break
        yield item