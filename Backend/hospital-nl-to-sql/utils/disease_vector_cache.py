"""
Disease Vector Cache — FAISS-based semantic search for disease name resolution.

Tier 3 fallback in the disease matching pipeline:
  Tier 1: Exact keyword match in domain_dictionary.py BUSINESS_TERM_HINTS
  Tier 2: Fuzzy match against abbreviation + synonym expansion
  Tier 3: This module — FAISS vector similarity search against all actual
          disease_standard_name values in the database

SYNONYM EXPANSION:
  Before FAISS search, expands vague symptoms/abbreviations to medical terms.
  "heart pain" → "cardiovascular cardiac chest pain"
  "sugar" → "diabetes mellitus"
  "BP" → "hypertension blood pressure"
  This dramatically improves recall for colloquial/vague queries.
"""
import re
import psycopg2
import faiss
import logging
from sentence_transformers import SentenceTransformer

logger = logging.getLogger("medical.disease_vector_cache")


# ══════════════════════════════════════════════════════════════
# SYMPTOM → MEDICAL TERM EXPANSION
# Maps vague/colloquial terms to standard medical vocabulary
# ══════════════════════════════════════════════════════════════
SYMPTOM_SYNONYMS = {
    # Cardiovascular
    "heart pain": "cardiovascular cardiac chest pain angina",
    "chest pain": "cardiovascular cardiac angina thoracic",
    "heart attack": "myocardial infarction cardiac arrest",
    "heart problem": "cardiovascular cardiac disease",
    "bp": "hypertension blood pressure",
    "high bp": "hypertension",
    "low bp": "hypotension",
    "palpitation": "cardiac arrhythmia tachycardia",

    # Respiratory
    "breathing problem": "respiratory dyspnea asthma copd",
    "cough": "respiratory bronchitis pneumonia",
    "breathless": "dyspnea respiratory failure",
    "asthma": "asthma bronchial",

    # Metabolic
    "sugar": "diabetes mellitus glucose",
    "high sugar": "diabetes mellitus hyperglycemia",
    "thyroid": "thyroid hypothyroidism hyperthyroidism",

    # Musculoskeletal
    "back pain": "musculoskeletal lumbar spine dorsalgia",
    "joint pain": "arthralgia arthritis musculoskeletal",
    "knee pain": "knee arthritis musculoskeletal",
    "fracture": "fracture bone injury trauma",
    "slip disc": "intervertebral disc prolapse lumbar",

    # Mental health
    "depression": "depressive disorder mental health",
    "anxiety": "anxiety disorder mental health",
    "stress": "acute stress disorder mental health psychological",
    "ptsd": "post traumatic stress disorder mental health",
    "insomnia": "sleep disorder insomnia",

    # Infectious
    "fever": "pyrexia infectious febrile",
    "malaria": "malaria plasmodium",
    "dengue": "dengue fever viral hemorrhagic",
    "covid": "coronavirus sars cov covid",
    "tb": "tuberculosis mycobacterium",
    "typhoid": "typhoid enteric fever salmonella",

    # Digestive
    "stomach pain": "abdominal pain gastric digestive",
    "acidity": "gastritis acid reflux gerd",
    "loose motion": "diarrhea gastroenteritis",
    "piles": "hemorrhoids anorectal",
    "appendix": "appendicitis",
    "hernia": "inguinal hernia abdominal wall",

    # Skin
    "skin rash": "dermatitis eczema skin eruption",
    "allergy": "allergic dermatitis urticaria hypersensitivity",
    "fungal": "fungal infection dermatophytosis tinea",

    # Eye/Ear
    "eye problem": "ophthalmological eye disease conjunctivitis",
    "ear pain": "otitis ear infection otalgia",

    # Genito-urinary
    "kidney stone": "nephrolithiasis renal calculus urinary",
    "uti": "urinary tract infection cystitis",
    "prostate": "prostatic hyperplasia prostate",

    # Pregnancy
    "pregnancy": "pregnancy obstetric antenatal",
    "delivery": "childbirth delivery labour obstetric",
    "caesarean": "caesarean section csection obstetric",

    # Injuries
    "snake bite": "snake venom envenomation",
    "road accident": "road traffic accident injury trauma",
    "gunshot": "gunshot wound ballistic injury",
    "injury": "trauma injury wound",
    "burn": "burn thermal injury",
}


class DiseaseVectorCache:
    """Tier 3 Fallback: Live FAISS index of all actual DB standard disease names."""

    def __init__(self):
        self.model = None
        self.index = None
        self.disease_names = []
        self.disease_codes = []
        self.disease_chapters = []
        self.is_ready = False

    def initialize(self, dsn: str):
        """Load all unique diseases from Postgres and build FAISS index."""
        logger.info("Initializing DiseaseVectorCache from Postgres...")
        try:
            conn = psycopg2.connect(dsn)
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT disease_standard_name, 
                           MIN(diagnosis_code1d), 
                           MIN(icd_chapter)
                    FROM admissions_v2 
                    WHERE disease_standard_name IS NOT NULL 
                      AND diagnosis_code1d IS NOT NULL 
                    GROUP BY disease_standard_name
                """)
                rows = cur.fetchall()
                self.disease_names = [r[0] for r in rows]
                self.disease_codes = [r[1] for r in rows]
                self.disease_chapters = [r[2] for r in rows if r[2]]
            conn.close()

            logger.info(f"Loaded {len(self.disease_names)} unique diseases. Loading sentence-transformers...")
            self.model = SentenceTransformer('all-MiniLM-L6-v2')

            embeddings = self.model.encode(self.disease_names, show_progress_bar=False)
            self.index = faiss.IndexFlatIP(embeddings.shape[1])
            faiss.normalize_L2(embeddings)
            self.index.add(embeddings)

            self.is_ready = True
            logger.info("DiseaseVectorCache is hot and ready!")

        except Exception as e:
            logger.error(f"Failed to init DiseaseVectorCache: {e}", exc_info=True)

    def search(self, text: str, top_k: int = 3, threshold: float = 0.50) -> list[dict]:
        """
        Search query text against the disease FAISS index.

        Steps:
          1. Expand synonyms (vague terms → medical vocabulary)
          2. Remove noise words (how many, show, patients, etc.)
          3. Encode with sentence-transformers
          4. Search FAISS for nearest diseases
        """
        if not self.is_ready or not text or len(text.split()) < 2:
            return []

        # Step 1: Synonym expansion
        clean_query = self._expand_synonyms(text.lower())

        # Step 2: Remove noise words
        noise_words = [
            "how many", "what is", "find", "show", "get", "list", "cases", "of",
            "patients", "jawan", "jawans", "officer", "officers", "soldier", "soldiers",
            "dependent", "dependents", "with", "suffering", "from", "admitted",
            "hospitalized", "diagnosed", "treated", "total", "count", "number",
            "per", "each", "all", "the", "in", "for", "by", "and", "or",
        ]
        for word in noise_words:
            clean_query = re.sub(rf'\b{re.escape(word)}\b', '', clean_query)
        clean_query = clean_query.strip()

        if len(clean_query) < 3:
            return []

        # Step 3-4: Encode and search
        emb = self.model.encode([clean_query], show_progress_bar=False)
        faiss.normalize_L2(emb)
        distances, indices = self.index.search(emb, top_k)

        results = []
        for j in range(top_k):
            if j >= len(indices[0]):
                break
            score = distances[0][j]
            if score >= threshold:
                idx = indices[0][j]
                results.append({
                    "name": self.disease_names[idx],
                    "code": self.disease_codes[idx],
                    "score": float(score),
                })

        if results:
            logger.info(f"FAISS search '{clean_query[:50]}' → top match: "
                        f"'{results[0]['name']}' (score={results[0]['score']:.3f})")

        return results

    def _expand_synonyms(self, text: str) -> str:
        """Expand vague terms to medical vocabulary for better FAISS matching."""
        expanded = text
        for symptom, medical_terms in SYMPTOM_SYNONYMS.items():
            if symptom in expanded:
                expanded = expanded.replace(symptom, f"{symptom} {medical_terms}")
        return expanded


disease_vector_cache = DiseaseVectorCache()
