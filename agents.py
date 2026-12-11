import json
import logging
import warnings
from autogen import ConversableAgent, GroupChat, GroupChatManager, register_function
from config import fast_llm_config, reasoning_llm_config
from tools import search_openfda_drug, search_pubmed

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning)
logging.getLogger("autogen.oai.client").setLevel(logging.ERROR)


def run_consultation(patient_input: str) -> dict:
    """Runs a stateless 4-agent AG2 medical triage workflow and returns the full trace + final report."""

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

    def custom_speaker_selection(last_speaker, groupchat):
        messages = groupchat.messages
        if not messages:
            return patient_agent

        last_msg = messages[-1]

        if last_msg.get("tool_calls"):
            return tool_executor

        if last_speaker == tool_executor:
            for msg in reversed(messages[:-1]):
                caller_name = msg.get("name")
                if caller_name in agent_map:
                    return agent_map[caller_name]

        transitions = {
            user_proxy: patient_agent,
            patient_agent: symptom_analyzer,
            symptom_analyzer: pharmacy_agent,
            pharmacy_agent: consultation_advisor,
            consultation_advisor: None,
        }
        return transitions.get(last_speaker, None)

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

    trace = []
    final_report = ""

    for msg in groupchat.messages:
        name = msg.get("name", "System")
        content = msg.get("content") or ""

        if name == "User_Proxy":
            continue

        if msg.get("tool_calls"):
            for tc in msg["tool_calls"]:
                fn_name = tc.get("function", {}).get("name", "tool")
                fn_args = tc.get("function", {}).get("arguments", "{}")
                trace.append({
                    "agent": name,
                    "type": "tool_call",
                    "content": f"Calling `{fn_name}` with {fn_args}",
                })
            continue

        if msg.get("role") == "tool" or name == "Tool_Executor":
            trace.append({
                "agent": "Live API Tool",
                "type": "tool_result",
                "content": content,
            })
            continue

        if content.strip():
            trace.append({
                "agent": name,
                "type": "message",
                "content": content,
            })
            if name == "Consultation_Advisor":
                final_report = content

    return {
        "trace": trace,
        "final_report": final_report,
    }


if __name__ == "__main__":
    sample = "I have had a throbbing headache and fatigue for 3 days. I have been taking ibuprofen."
    result = run_consultation(sample)
    print("\n=== AGENT TRACE ===")
    for step in result["trace"]:
        print(f"[{step['agent']} | {step['type']}]\n{step['content'][:250]}\n")
    print("\n=== FINAL REPORT ===")
    print(result["final_report"])