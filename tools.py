import requests
from typing import Annotated

DRUG_ALIASES = {
    "paracetamol": "acetaminophen",
    "dolo": "acetaminophen",
    "dolo 650": "acetaminophen",
    "crocin": "acetaminophen",
    "calpol": "acetaminophen",
    "pacimol": "acetaminophen",
    "disprin": "aspirin",
    "ecosprin": "aspirin",
    "combiflam": "ibuprofen",
    "brufen": "ibuprofen",
    "meftal": "mefenamic acid",
    "meftal spas": "mefenamic acid",
    "pan 40": "pantoprazole",
    "pan d": "pantoprazole",
    "pantocid": "pantoprazole",
    "omez": "omeprazole",
    "rantac": "ranitidine",
    "gelusil": "aluminum hydroxide",
    "digene": "aluminum hydroxide",
    "okacet": "cetirizine",
    "cetzine": "cetirizine",
    "allegra": "fexofenadine",
    "montair lc": "montelukast",
    "azithral": "azithromycin",
    "augmentin": "amoxicillin",
    "mox": "amoxicillin",
    "sinarest": "chlorpheniramine",
    "cheston cold": "cetirizine",
    "vicks action 500": "acetaminophen",
    "saridon": "acetaminophen",
    "d cold total": "acetaminophen",
    "avil": "pheniramine",
    "benadryl": "diphenhydramine",
    "electral": "sodium chloride",
}


def resolve_drug_name(drug_name: str) -> str:
    cleaned = drug_name.strip().lower().replace("-", " ")
    cleaned = " ".join(cleaned.split())
    if cleaned in DRUG_ALIASES:
        return DRUG_ALIASES[cleaned]
    for alias, generic in DRUG_ALIASES.items():
        if alias in cleaned:
            return generic
    return drug_name.strip()


def search_openfda_drug(
    drug_name: Annotated[str, "Generic or Indian brand name of the medication, e.g. Dolo 650, ibuprofen"]
) -> str:
    resolved = resolve_drug_name(drug_name)
    url = "https://api.fda.gov/drug/label.json"
    params = {
        "search": f'openfda.generic_name:"{resolved}" OR openfda.brand_name:"{resolved}"',
        "limit": 1,
    }
    try:
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code != 200:
            return f"No OpenFDA label record found for '{drug_name}' (resolved as '{resolved}')."

        result = resp.json()["results"][0]
        warnings = result.get("warnings", ["No specific warnings listed."])[0][:600]
        dosage = result.get("dosage_and_administration", ["No dosage info listed."])[0][:400]
        interactions = result.get("drug_interactions", ["No drug interactions listed."])[0][:400]

        return (
            f"OpenFDA Data for {drug_name.title()} (Generic: {resolved.title()}):\n"
            f"- Warnings: {warnings}\n"
            f"- Dosage Notes: {dosage}\n"
            f"- Interactions: {interactions}"
        )
    except Exception as e:
        return f"OpenFDA lookup failed for '{drug_name}': {str(e)}"


def search_pubmed(
    query: Annotated[str, "Medical condition or symptom keywords, e.g. persistent headache fatigue"]
) -> str:
    try:
        search_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
        search_params = {
            "db": "pubmed",
            "term": query,
            "retmax": 3,
            "sort": "relevance",
            "retmode": "json",
        }
        search_resp = requests.get(search_url, params=search_params, timeout=10).json()
        pmids = search_resp.get("esearchresult", {}).get("idlist", [])

        if not pmids:
            return f"No PubMed articles found for '{query}'."

        summary_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
        summary_params = {
            "db": "pubmed",
            "id": ",".join(pmids),
            "retmode": "json",
        }
        summary_resp = requests.get(summary_url, params=summary_params, timeout=10).json()
        result_data = summary_resp.get("result", {})

        articles = []
        for pmid in pmids:
            info = result_data.get(pmid, {})
            title = info.get("title", "Untitled")
            pubdate = info.get("pubdate", "Unknown date")
            journal = info.get("source", "Unknown journal")
            link = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
            articles.append(f"- {title} ({journal}, {pubdate}) | {link}")

        return "PubMed Research Results:\n" + "\n".join(articles)
    except Exception as e:
        return f"PubMed lookup failed for '{query}': {str(e)}"