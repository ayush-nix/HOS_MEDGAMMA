"""
Medical Domain Dictionary — Military Hospital NL2SQL System (v3 Production)

ICD-10 CODE STRATEGY (hybrid, from DB audit):
  • General disease group  → icd_chapter = 'I' (uses the icd_chapter column directly)
  • Specific disease        → diagnosis_code1d LIKE 'I10%' (exact ICD code range)
  • Text-searchable disease → disease_standard_name ILIKE '%DENGUE%' with ICD fallback

DB COLUMNS available for disease filtering:
  diagnosis_code1d, disease_standard_name, icd_chapter, icd_chapter_name,
  diagnosis_filled, icd_cause_code1a, icd_cause_code1d, icd_cause_code2d

MORTALITY DEFINITIONS (from WHO standards):
  • Neonatal mortality  = is_death = 1 AND age_composite_days < 28
  • Infant mortality    = is_death = 1 AND age_year < 1 (or age_composite_days < 365)
  • Maternal mortality  = is_death = 1 AND icd_chapter = 'O' AND sex = 'F'
                          (death during pregnancy or within 6 weeks of delivery)

DEFAULT FILTER STRATEGY:
  • Default: category = 'OR' AND admsn_type = 'FRESH' AND relation = 'SELF'
  • Override terms that SKIP defaults are tracked in SKIP_*_DEFAULT sets below
"""
import logging

logger = logging.getLogger("medical.domain_dictionary")

# ══════════════════════════════════════════════════════════════════
# ABBREVIATIONS — 100+ military/medical abbreviations → full forms
# ══════════════════════════════════════════════════════════════════
ABBREVIATIONS = {
    # ── Military ranks ──
    "sep": "sepoy", "nk": "naik", "l/nk": "lance naik",
    "hav": "havildar", "l/hav": "lance havildar",
    "nb sub": "naib subedar", "sub": "subedar", "sub maj": "subedar major",
    "lt": "lieutenant", "capt": "captain", "maj": "major",
    "lt col": "lieutenant colonel", "col": "colonel",
    "brig": "brigadier", "maj gen": "major general",
    "lt gen": "lieutenant general", "gen": "general",
    "gnr": "gunner", "cfn": "craftsman", "rfn": "rifleman",
    "pnr": "pioneer", "rect": "recruit",

    # ── Military structure ──
    "or": "other ranks", "jco": "junior commissioned officer",
    "mns": "military nursing service", "dsc": "defence service corps",
    "asc": "army service corps", "eme": "electrical and mechanical engineers",
    "amc": "army medical corps", "aoc": "army ordnance corps",

    # ── Medical admin ──
    "echs": "ex-servicemen contributory health scheme",
    "pmb": "permanent medical board", "rsmb": "release service medical board",
    "imb": "invalidment medical board", "rmb": "review medical board",
    "pme": "periodic medical examination", "med bd": "medical board",
    "s/l": "sick leave", "los": "length of stay",
    "icd": "international classification of diseases",
    "nbb": "newborn baby", "dschrg": "discharge", "admsn": "admission",
    "mh": "military hospital", "ch": "command hospital",
    "bh": "base hospital", "ah": "army hospital",

    # ── Commands ──
    "wc": "western command", "ec": "eastern command",
    "nc": "northern command", "sc": "southern command",
    "swc": "south western command", "cc": "central command",

    # ── Disease abbreviations (CRITICAL) ──
    "cad": "coronary artery disease", "ihd": "ischemic heart disease",
    "htn": "hypertension", "t2dm": "type 2 diabetes mellitus",
    "dm": "diabetes mellitus",
    "copd": "chronic obstructive pulmonary disease",
    "ads": "alcohol dependence syndrome",
    "ptsd": "post traumatic stress disorder",
    "ocd": "obsessive compulsive disorder",
    "ivdp": "intervertebral disc prolapse",
    "bph": "benign prostatic hyperplasia",
    "dvt": "deep vein thrombosis", "pe": "pulmonary embolism",
    "uti": "urinary tract infection",
    "urti": "upper respiratory tract infection",
    "lrti": "lower respiratory tract infection",
    "acs": "acute coronary syndrome", "mi": "myocardial infarction",
    "cva": "cerebrovascular accident", "tia": "transient ischemic attack",
    "ckd": "chronic kidney disease", "aki": "acute kidney injury",
    "gerd": "gastroesophageal reflux disease",
    "apd": "acid peptic disease", "ibs": "irritable bowel syndrome",
    "oa": "osteoarthritis", "ra": "rheumatoid arthritis",
    "tb": "tuberculosis", "hiv": "human immunodeficiency virus",
    "lbp": "low back pain", "sle": "systemic lupus erythematosus",
}

# ══════════════════════════════════════════════════════════════════
# BUSINESS TERM HINTS — Hybrid: icd_chapter for general, code for specific
# ══════════════════════════════════════════════════════════════════
BUSINESS_TERM_HINTS = {

    # ══════════════════════════════════════════════════════
    # CHAPTER A+B: INFECTIOUS & PARASITIC (A00-B99)
    # General → icd_chapter, Specific → diagnosis_code1d LIKE
    # ══════════════════════════════════════════════════════
    "infectious disease": "Filter by icd_chapter IN ('A','B') — Infectious & Parasitic Diseases",
    "infectious": "Filter by icd_chapter IN ('A','B')",
    "dengue": "Filter by disease_standard_name ILIKE '%DENGUE%' OR diagnosis_code1d LIKE 'A90%' OR diagnosis_code1d LIKE 'A91%'",
    "malaria": "Filter by disease_standard_name ILIKE '%MALARIA%' OR diagnosis_code1d LIKE 'B50%' OR diagnosis_code1d LIKE 'B51%' OR diagnosis_code1d LIKE 'B52%' OR diagnosis_code1d LIKE 'B53%' OR diagnosis_code1d LIKE 'B54%'",
    "tuberculosis": "Filter by diagnosis_code1d LIKE 'A15%' OR diagnosis_code1d LIKE 'A16%' OR diagnosis_code1d LIKE 'A17%' OR diagnosis_code1d LIKE 'A18%' OR diagnosis_code1d LIKE 'A19%'",
    "tb": "Filter by diagnosis_code1d LIKE 'A15%' OR diagnosis_code1d LIKE 'A16%'",
    "typhoid": "Filter by diagnosis_code1d LIKE 'A01%'",
    "cholera": "Filter by diagnosis_code1d LIKE 'A00%'",
    "chickenpox": "Filter by diagnosis_code1d LIKE 'B01%'",
    "measles": "Filter by diagnosis_code1d LIKE 'B05%'",
    "hepatitis": "Filter by diagnosis_code1d LIKE 'B15%' OR diagnosis_code1d LIKE 'B16%' OR diagnosis_code1d LIKE 'B17%' OR diagnosis_code1d LIKE 'B18%' OR diagnosis_code1d LIKE 'B19%'",
    "jaundice": "Filter by diagnosis_code1d LIKE 'B15%' OR diagnosis_code1d LIKE 'B16%' OR diagnosis_code1d LIKE 'B17%' OR diagnosis_code1d LIKE 'B18%' OR diagnosis_code1d LIKE 'B19%' OR diagnosis_code1d LIKE 'R17%'",
    "diarrhoea": "Filter by diagnosis_code1d LIKE 'A09%'",
    "diarrhea": "Filter by diagnosis_code1d LIKE 'A09%'",
    "food poisoning": "Filter by diagnosis_code1d LIKE 'A05%'",
    "leprosy": "Filter by diagnosis_code1d LIKE 'A30%'",
    "hiv": "Filter by diagnosis_code1d LIKE 'B20%' OR diagnosis_code1d LIKE 'B21%' OR diagnosis_code1d LIKE 'B22%' OR diagnosis_code1d LIKE 'B23%' OR diagnosis_code1d LIKE 'B24%'",
    "viral fever": "Filter by disease_standard_name ILIKE '%VIRAL%FEVER%' OR diagnosis_code1d LIKE 'B34%' OR diagnosis_code1d LIKE 'R50%'",
    "covid": "Filter by diagnosis_code1d LIKE 'U07%'",
    "coronavirus": "Filter by diagnosis_code1d LIKE 'U07%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER C-D: NEOPLASMS & BLOOD DISORDERS
    # ══════════════════════════════════════════════════════
    "cancer": "Filter by icd_chapter = 'C' — Malignant neoplasms (C00-C97)",
    "tumor": "Filter by icd_chapter IN ('C','D') — All neoplasms",
    "neoplasm": "Filter by icd_chapter IN ('C','D')",
    "breast cancer": "Filter by diagnosis_code1d LIKE 'C50%'",
    "anaemia": "Filter by diagnosis_code1d LIKE 'D50%' OR diagnosis_code1d LIKE 'D64%'",
    "anemia": "Filter by diagnosis_code1d LIKE 'D50%' OR diagnosis_code1d LIKE 'D64%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER E: ENDOCRINE, NUTRITIONAL & METABOLIC
    # ══════════════════════════════════════════════════════
    "endocrine": "Filter by icd_chapter = 'E' — Endocrine, nutritional & metabolic diseases",
    "diabetes": "Filter by diagnosis_code1d LIKE 'E10%' OR diagnosis_code1d LIKE 'E11%' OR diagnosis_code1d LIKE 'E12%' OR diagnosis_code1d LIKE 'E13%' OR diagnosis_code1d LIKE 'E14%'",
    "sugar": "Filter by diagnosis_code1d LIKE 'E10%' OR diagnosis_code1d LIKE 'E11%' — Diabetes (sugar in Indian context)",
    "type 2 diabetes": "Filter by diagnosis_code1d LIKE 'E11%'",
    "type 1 diabetes": "Filter by diagnosis_code1d LIKE 'E10%'",
    "thyroid": "Filter by diagnosis_code1d LIKE 'E00%' OR diagnosis_code1d LIKE 'E01%' OR diagnosis_code1d LIKE 'E02%' OR diagnosis_code1d LIKE 'E03%' OR diagnosis_code1d LIKE 'E04%' OR diagnosis_code1d LIKE 'E05%' OR diagnosis_code1d LIKE 'E06%' OR diagnosis_code1d LIKE 'E07%'",
    "obesity": "Filter by diagnosis_code1d LIKE 'E66%'",
    "malnutrition": "Filter by diagnosis_code1d LIKE 'E4%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER F: MENTAL & BEHAVIOURAL DISORDERS
    # General → icd_chapter = 'F', Specific → code LIKE
    # ══════════════════════════════════════════════════════
    "mental health": "Filter by icd_chapter = 'F' — Mental & Behavioural Disorders",
    "psychiatric": "Filter by icd_chapter = 'F'",
    "mental illness": "Filter by icd_chapter = 'F'",
    "alcohol": "Filter by diagnosis_code1d LIKE 'F10%'",
    "drinking": "Filter by diagnosis_code1d LIKE 'F10%' — Alcohol dependence / ADS",
    "alcoholism": "Filter by diagnosis_code1d LIKE 'F10.2%'",
    "substance abuse": "Filter by diagnosis_code1d LIKE 'F1%' — All substance use disorders (F10-F19)",
    "drug abuse": "Filter by diagnosis_code1d LIKE 'F11%' OR diagnosis_code1d LIKE 'F12%' OR diagnosis_code1d LIKE 'F13%' OR diagnosis_code1d LIKE 'F14%' OR diagnosis_code1d LIKE 'F15%' OR diagnosis_code1d LIKE 'F16%' OR diagnosis_code1d LIKE 'F17%' OR diagnosis_code1d LIKE 'F18%' OR diagnosis_code1d LIKE 'F19%'",
    "depression": "Filter by diagnosis_code1d LIKE 'F32%' OR diagnosis_code1d LIKE 'F33%'",
    "anxiety": "Filter by diagnosis_code1d LIKE 'F40%' OR diagnosis_code1d LIKE 'F41%'",
    "ptsd": "Filter by diagnosis_code1d LIKE 'F43%'",
    "stress": "Filter by diagnosis_code1d LIKE 'F43%' — Stress reactions / adjustment disorder",
    "bipolar": "Filter by diagnosis_code1d LIKE 'F31%'",
    "schizophrenia": "Filter by diagnosis_code1d LIKE 'F20%'",
    "psychosis": "Filter by diagnosis_code1d LIKE 'F20%' OR diagnosis_code1d LIKE 'F23%' OR diagnosis_code1d LIKE 'F29%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER G: NERVOUS SYSTEM
    # ══════════════════════════════════════════════════════
    "nervous system": "Filter by icd_chapter = 'G' — Nervous System Diseases",
    "epilepsy": "Filter by diagnosis_code1d LIKE 'G40%' OR diagnosis_code1d LIKE 'G41%'",
    "seizure": "Filter by diagnosis_code1d LIKE 'G40%' OR diagnosis_code1d LIKE 'G41%'",
    "fits": "Filter by diagnosis_code1d LIKE 'G40%' — Epilepsy (fits in Indian context)",
    "migraine": "Filter by diagnosis_code1d LIKE 'G43%'",
    "paralysis": "Filter by diagnosis_code1d LIKE 'G80%' OR diagnosis_code1d LIKE 'G81%' OR diagnosis_code1d LIKE 'G82%' OR diagnosis_code1d LIKE 'G83%'",
    "neuropathy": "Filter by diagnosis_code1d LIKE 'G6%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER H: EYE & EAR
    # ══════════════════════════════════════════════════════
    "eye disease": "Filter by icd_chapter = 'H' — Eye & Ear Diseases",
    "cataract": "Filter by diagnosis_code1d LIKE 'H25%' OR diagnosis_code1d LIKE 'H26%'",
    "hearing loss": "Filter by diagnosis_code1d LIKE 'H90%' OR diagnosis_code1d LIKE 'H91%'",
    "deafness": "Filter by diagnosis_code1d LIKE 'H90%' OR diagnosis_code1d LIKE 'H91%'",
    "ear disease": "Filter by diagnosis_code1d LIKE 'H6%' OR diagnosis_code1d LIKE 'H7%' OR diagnosis_code1d LIKE 'H8%' OR diagnosis_code1d LIKE 'H9%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER I: CIRCULATORY SYSTEM (HEART)
    # General → icd_chapter = 'I', Specific → code LIKE
    # ══════════════════════════════════════════════════════
    "heart disease": "Filter by icd_chapter = 'I' — Circulatory System Diseases",
    "cardiac": "Filter by icd_chapter = 'I'",
    "cardiovascular": "Filter by icd_chapter = 'I'",
    "heart problem": "Filter by icd_chapter = 'I'",
    "hypertension": "Filter by diagnosis_code1d LIKE 'I10%'",
    "high bp": "Filter by diagnosis_code1d LIKE 'I10%'",
    "bp": "Filter by diagnosis_code1d LIKE 'I10%' — hypertension",
    "heart attack": "Filter by diagnosis_code1d LIKE 'I21%' OR diagnosis_code1d LIKE 'I22%'",
    "ihd": "Filter by diagnosis_code1d LIKE 'I20%' OR diagnosis_code1d LIKE 'I21%' OR diagnosis_code1d LIKE 'I22%' OR diagnosis_code1d LIKE 'I23%' OR diagnosis_code1d LIKE 'I24%' OR diagnosis_code1d LIKE 'I25%'",
    "cad": "Filter by diagnosis_code1d LIKE 'I25%' — Coronary artery disease",
    "coronary": "Filter by diagnosis_code1d LIKE 'I20%' OR diagnosis_code1d LIKE 'I25%'",
    "stroke": "Filter by diagnosis_code1d LIKE 'I60%' OR diagnosis_code1d LIKE 'I61%' OR diagnosis_code1d LIKE 'I62%' OR diagnosis_code1d LIKE 'I63%' OR diagnosis_code1d LIKE 'I64%'",
    "cerebrovascular": "Filter by diagnosis_code1d LIKE 'I6%'",
    "varicose": "Filter by diagnosis_code1d LIKE 'I83%'",
    "dvt": "Filter by diagnosis_code1d LIKE 'I80%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER J: RESPIRATORY
    # General → icd_chapter = 'J', Specific → code LIKE
    # ══════════════════════════════════════════════════════
    "respiratory": "Filter by icd_chapter = 'J' — Respiratory System Diseases",
    "pneumonia": "Filter by diagnosis_code1d LIKE 'J12%' OR diagnosis_code1d LIKE 'J13%' OR diagnosis_code1d LIKE 'J18%'",
    "asthma": "Filter by diagnosis_code1d LIKE 'J45%' OR diagnosis_code1d LIKE 'J46%'",
    "copd": "Filter by diagnosis_code1d LIKE 'J44%'",
    "bronchitis": "Filter by diagnosis_code1d LIKE 'J20%' OR diagnosis_code1d LIKE 'J40%' OR diagnosis_code1d LIKE 'J42%'",
    "tonsillitis": "Filter by diagnosis_code1d LIKE 'J03%'",
    "upper respiratory": "Filter by diagnosis_code1d LIKE 'J00%' OR diagnosis_code1d LIKE 'J01%' OR diagnosis_code1d LIKE 'J02%' OR diagnosis_code1d LIKE 'J03%' OR diagnosis_code1d LIKE 'J06%'",
    "lower respiratory": "Filter by diagnosis_code1d LIKE 'J20%' OR diagnosis_code1d LIKE 'J22%'",
    "cold": "Filter by diagnosis_code1d LIKE 'J00%' OR diagnosis_code1d LIKE 'J06%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER K: DIGESTIVE
    # General → icd_chapter = 'K', Specific → code LIKE
    # ══════════════════════════════════════════════════════
    "digestive": "Filter by icd_chapter = 'K' — Digestive System Diseases",
    "stomach": "Filter by icd_chapter = 'K'",
    "stomach problem": "Filter by icd_chapter = 'K'",
    "appendicitis": "Filter by diagnosis_code1d LIKE 'K35%'",
    "hernia": "Filter by diagnosis_code1d LIKE 'K40%' OR diagnosis_code1d LIKE 'K41%' OR diagnosis_code1d LIKE 'K42%' OR diagnosis_code1d LIKE 'K43%' OR diagnosis_code1d LIKE 'K44%' OR diagnosis_code1d LIKE 'K45%' OR diagnosis_code1d LIKE 'K46%'",
    "gallstone": "Filter by diagnosis_code1d LIKE 'K80%'",
    "gall bladder": "Filter by diagnosis_code1d LIKE 'K80%' OR diagnosis_code1d LIKE 'K81%' OR diagnosis_code1d LIKE 'K82%'",
    "liver disease": "Filter by diagnosis_code1d LIKE 'K70%' OR diagnosis_code1d LIKE 'K71%' OR diagnosis_code1d LIKE 'K72%' OR diagnosis_code1d LIKE 'K73%' OR diagnosis_code1d LIKE 'K74%' OR diagnosis_code1d LIKE 'K76%'",
    "pancreatitis": "Filter by diagnosis_code1d LIKE 'K85%' OR diagnosis_code1d LIKE 'K86%'",
    "acidity": "Filter by diagnosis_code1d LIKE 'K21%' OR diagnosis_code1d LIKE 'K29%'",
    "gastritis": "Filter by diagnosis_code1d LIKE 'K29%'",
    "ulcer": "Filter by diagnosis_code1d LIKE 'K25%' OR diagnosis_code1d LIKE 'K26%' OR diagnosis_code1d LIKE 'K27%'",
    "piles": "Filter by diagnosis_code1d LIKE 'K64%' OR diagnosis_code1d LIKE 'I84%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER L: SKIN
    # ══════════════════════════════════════════════════════
    "skin disease": "Filter by icd_chapter = 'L' — Skin Diseases",
    "skin": "Filter by icd_chapter = 'L'",
    "cellulitis": "Filter by diagnosis_code1d LIKE 'L03%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER M: MUSCULOSKELETAL
    # ══════════════════════════════════════════════════════
    "musculoskeletal": "Filter by icd_chapter = 'M' — Musculoskeletal Diseases",
    "back pain": "Filter by diagnosis_code1d LIKE 'M54%'",
    "low back pain": "Filter by diagnosis_code1d LIKE 'M54.5%'",
    "lbp": "Filter by diagnosis_code1d LIKE 'M54.5%'",
    "disc": "Filter by diagnosis_code1d LIKE 'M50%' OR diagnosis_code1d LIKE 'M51%'",
    "ivdp": "Filter by diagnosis_code1d LIKE 'M51%'",
    "spondylosis": "Filter by diagnosis_code1d LIKE 'M47%'",
    "arthritis": "Filter by diagnosis_code1d LIKE 'M05%' OR diagnosis_code1d LIKE 'M06%' OR diagnosis_code1d LIKE 'M15%' OR diagnosis_code1d LIKE 'M16%' OR diagnosis_code1d LIKE 'M17%' OR diagnosis_code1d LIKE 'M19%'",
    "knee": "Filter by diagnosis_code1d LIKE 'M17%' OR diagnosis_code1d LIKE 'M23%'",
    "joint pain": "Filter by diagnosis_code1d LIKE 'M25%' OR diagnosis_code1d LIKE 'M79%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER N: GENITOURINARY
    # ══════════════════════════════════════════════════════
    "kidney": "Filter by icd_chapter = 'N' — Genitourinary Diseases",
    "kidney stone": "Filter by diagnosis_code1d LIKE 'N20%' OR diagnosis_code1d LIKE 'N21%' OR diagnosis_code1d LIKE 'N23%'",
    "uti": "Filter by diagnosis_code1d LIKE 'N39%'",
    "renal failure": "Filter by diagnosis_code1d LIKE 'N17%' OR diagnosis_code1d LIKE 'N18%' OR diagnosis_code1d LIKE 'N19%'",
    "ckd": "Filter by diagnosis_code1d LIKE 'N18%'",
    "prostate": "Filter by diagnosis_code1d LIKE 'N40%' OR diagnosis_code1d LIKE 'N41%'",
    "bph": "Filter by diagnosis_code1d LIKE 'N40%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER O: PREGNANCY & DELIVERY
    # ══════════════════════════════════════════════════════
    "pregnancy": "Filter by icd_chapter = 'O' — Pregnancy & Childbirth. NOTE: almost always dependents, skip relation='SELF'!",
    "delivery": "Filter by diagnosis_code1d LIKE 'O80%' OR diagnosis_code1d LIKE 'O81%' OR diagnosis_code1d LIKE 'O82%' OR diagnosis_code1d LIKE 'O84%'. NOTE: skip relation='SELF'!",
    "caesarean": "Filter by diagnosis_code1d LIKE 'O82%'",
    "c-section": "Filter by diagnosis_code1d LIKE 'O82%'",
    "normal delivery": "Filter by diagnosis_code1d LIKE 'O80%'",
    "miscarriage": "Filter by diagnosis_code1d LIKE 'O03%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER S-T: INJURIES & EXTERNAL CAUSES
    # General → icd_chapter = 'S', Specific → code LIKE
    # ══════════════════════════════════════════════════════
    "injury": "Filter by icd_chapter = 'S' — Injury (Body Region)",
    "fracture": "Filter by diagnosis_code1d LIKE 'S%2' — fracture codes end in 2",
    "broken bone": "Filter by diagnosis_code1d LIKE 'S%2'",
    "head injury": "Filter by diagnosis_code1d LIKE 'S0%'",
    "spinal injury": "Filter by diagnosis_code1d LIKE 'S1%'",
    "fall": "Filter by diagnosis_code1d LIKE 'W0%' OR diagnosis_code1d LIKE 'W1%'",
    "snake bite": "Filter by diagnosis_code1d LIKE 'T63.0%' OR diagnosis_code1d LIKE 'X20%'",
    "burn": "Filter by diagnosis_code1d LIKE 'T20%' OR diagnosis_code1d LIKE 'T21%' OR diagnosis_code1d LIKE 'T22%' OR diagnosis_code1d LIKE 'T23%' OR diagnosis_code1d LIKE 'T24%' OR diagnosis_code1d LIKE 'T25%' OR diagnosis_code1d LIKE 'T30%' OR diagnosis_code1d LIKE 'T31%'",
    "burns": "Filter by diagnosis_code1d LIKE 'T20%' OR diagnosis_code1d LIKE 'T21%' OR diagnosis_code1d LIKE 'T22%' OR diagnosis_code1d LIKE 'T23%' OR diagnosis_code1d LIKE 'T24%' OR diagnosis_code1d LIKE 'T25%' OR diagnosis_code1d LIKE 'T30%' OR diagnosis_code1d LIKE 'T31%'. For type: superficial=diagnosis_code1d ending in '.0', deep=ending in '.3', full=ending in '.7'",
    "superficial burn": "Filter by diagnosis_code1d SIMILAR TO 'T2[0-9].0%'",
    "deep burn": "Filter by diagnosis_code1d SIMILAR TO 'T2[0-9].3%'",
    "heat stroke": "Filter by diagnosis_code1d LIKE 'T67%'",
    "heat injury": "Filter by diagnosis_code1d LIKE 'T67%'",
    "cold injury": "Filter by diagnosis_code1d LIKE 'T33%' OR diagnosis_code1d LIKE 'T34%' OR diagnosis_code1d LIKE 'T35%' OR diagnosis_code1d LIKE 'T69%'",
    "frostbite": "Filter by diagnosis_code1d LIKE 'T33%' OR diagnosis_code1d LIKE 'T34%' OR diagnosis_code1d LIKE 'T35%'",
    "hypothermia": "Filter by diagnosis_code1d LIKE 'T68%'",
    "high altitude": "Filter by diagnosis_code1d LIKE 'T70%' — high altitude related illness",
    "altitude sickness": "Filter by diagnosis_code1d LIKE 'T70.2%'",
    "dog bite": "Filter by icd_cause_code1d LIKE 'W54%' OR disease_standard_name ILIKE '%DOG%BITE%'. Class: 1=no skin break, 2=scratch, 3=bite wound",
    "dog bites": "Filter by icd_cause_code1d LIKE 'W54%' OR disease_standard_name ILIKE '%DOG%BITE%'",
    "stress fracture": "Filter by diagnosis_code1d LIKE 'M84.3%' — stress fracture, training related",
    "training injury": "Filter by diagnosis_code1d LIKE 'M84.3%' OR diagnosis_code1d LIKE 'S%' — training related injuries incl stress fracture",
    "poisoning": "Filter by diagnosis_code1d LIKE 'T36%' OR diagnosis_code1d LIKE 'T50%' OR diagnosis_code1d LIKE 'T65%'",
    "suicide": "Filter by diagnosis_code1d LIKE 'X6%' OR diagnosis_code1d LIKE 'X7%' OR diagnosis_code1d LIKE 'X8%'",
    "suicide attempt": "Filter by diagnosis_code1d LIKE 'X6%' OR diagnosis_code1d LIKE 'X7%' OR diagnosis_code1d LIKE 'X8%'",
    "self harm": "Filter by diagnosis_code1d LIKE 'X7%' OR diagnosis_code1d LIKE 'X8%'",

    # ══════════════════════════════════════════════════════
    # CHAPTER Z: HEALTH SERVICES / EXAMINATIONS
    # ══════════════════════════════════════════════════════
    "sick attendant": "Filter by diagnosis_code1d LIKE 'Z76.3%'",
    "health checkup": "Filter by diagnosis_code1d LIKE 'Z10%'",
    "follow up": "Filter by diagnosis_code1d LIKE 'Z09%'",
    "antenatal": "Filter by diagnosis_code1d LIKE 'Z36%'",
    "screening": "Filter by diagnosis_code1d LIKE 'Z12%' OR diagnosis_code1d LIKE 'Z13%' OR diagnosis_code1d LIKE 'Z36%'",

    # ══════════════════════════════════════════════════════
    # MORTALITY / DEATH
    # ══════════════════════════════════════════════════════
    "died": "Filter by is_death = 1",
    "mortality": "Filter by is_death = 1",
    "death rate": "Use ROUND(CAST(SUM(CASE WHEN is_death = 1 THEN 1 ELSE 0 END) AS NUMERIC) * 1000.0 / NULLIF(COUNT(*), 0), 2) for mortality rate per 1000",
    "mortality rate": "Use ROUND(CAST(SUM(CASE WHEN is_death = 1 THEN 1 ELSE 0 END) AS NUMERIC) * 1000.0 / NULLIF(COUNT(*), 0), 2) for rate per 1000",
    "deaths": "Filter by is_death = 1 (covers disposal IN ('DEATH','FOUNDDEAD'))",
    "found dead": "Filter by disposal = 'FOUNDDEAD'. NOTE: skip admsn_type='FRESH' default!",
    "brought dead": "Filter by admsn_type = 'FOUNDDEAD'. NOTE: skip admsn_type='FRESH' default!",
    "infant mortality": "Death of infant under 1 year: is_death = 1 AND age_year < 1. Rate = deaths / total_births * 1000. NOTE: skip relation='SELF'!",
    "infant mortality rate": "ROUND(CAST(SUM(CASE WHEN is_death = 1 AND age_year < 1 THEN 1 ELSE 0 END) AS NUMERIC) * 1000.0 / NULLIF(SUM(CASE WHEN is_newborn = 1 THEN 1 ELSE 0 END), 0), 2) GROUP BY data_year. NOTE: skip relation='SELF'!",
    "neonatal mortality": "Death of newborn under 28 days: is_death = 1 AND age_composite_days < 28. Rate per 1000 live births. NOTE: skip relation='SELF'!",
    "neonatal mortality rate": "ROUND(CAST(SUM(CASE WHEN is_death = 1 AND age_composite_days < 28 THEN 1 ELSE 0 END) AS NUMERIC) * 1000.0 / NULLIF(SUM(CASE WHEN is_newborn = 1 THEN 1 ELSE 0 END), 0), 2) GROUP BY data_year. NOTE: skip relation='SELF'!",
    "maternal mortality": "Death during pregnancy/childbirth: is_death = 1 AND icd_chapter = 'O' AND sex = 'F'. Death within 6 weeks of termination of pregnancy. NOTE: skip relation='SELF'!",
    "maternal mortality rate": "ROUND(CAST(SUM(CASE WHEN is_death = 1 AND icd_chapter = 'O' AND sex = 'F' THEN 1 ELSE 0 END) AS NUMERIC) * 100000.0 / NULLIF(SUM(CASE WHEN icd_chapter = 'O' THEN 1 ELSE 0 END), 0), 2) — per 100K pregnancies. GROUP BY data_year. NOTE: skip relation='SELF'!",
    "survived": "Filter by is_death = 0",
    "new born": "Filter by is_newborn = 1. Note: skip relation='SELF' default!",
    "infant": "Filter by age_year < 1 OR is_newborn = 1. Note: skip relation='SELF' default!",
    "dog bite": "Filter by icd_cause_code1d LIKE 'W54%'. Group by: CASE WHEN icd_cause_code1d LIKE '%0' THEN 'Class 1' WHEN icd_cause_code1d LIKE '%1' THEN 'Class 2' WHEN icd_cause_code1d LIKE '%2' THEN 'Class 3' ELSE 'Unknown' END AS dog_bite_class. IMPORTANT: In PostgreSQL, if you use a CASE statement in SELECT, you must GROUP BY 1.",
    "snake bite": "Filter by icd_cause_code1d LIKE 'X20%'. Group by: CASE WHEN icd_cause_code1d LIKE '%0' THEN 'Venomous' WHEN icd_cause_code1d LIKE '%1' THEN 'Non-venomous' ELSE 'Unknown' END AS snake_bite_class. IMPORTANT: In PostgreSQL, if you use a CASE statement in SELECT, you must GROUP BY 1.",
    "heat stroke": "Filter by diagnosis_code1d LIKE 'T67%'",
    "sector": "Group by command (sector means command in military context)",

    # ══════════════════════════════════════════════════════
    # PATIENT IDENTITY & RELATION
    # ══════════════════════════════════════════════════════
    "soldier": "Filter by relation = 'SELF'",
    "soldiers": "Filter by relation = 'SELF'",
    "serviceman": "Filter by relation = 'SELF'",
    "jawan": "Filter by category = 'OR' (other ranks = enlisted soldiers, 83% of data)",
    "jawans": "Filter by category = 'OR'",
    "dependent": "Filter by relation = 'DEPENDENTS'. NOTE: skip relation='SELF' default!",
    "dependents": "Filter by relation = 'DEPENDENTS'. NOTE: skip relation='SELF' default!",
    "family member": "Filter by relation = 'DEPENDENTS'. NOTE: skip relation='SELF' default!",
    "family": "Filter by relation = 'DEPENDENTS'. NOTE: skip relation='SELF' default!",
    "wife": "Filter by relationship = 'WIFEOF' AND relation = 'DEPENDENTS'. NOTE: skip relation='SELF'!",
    "wives": "Filter by relationship = 'WIFEOF' AND relation = 'DEPENDENTS'. NOTE: skip relation='SELF'!",
    "son": "Filter by relationship = 'SONOF' AND relation = 'DEPENDENTS'. NOTE: skip relation='SELF'!",
    "daughter": "Filter by relationship = 'DAUGHTEROF' AND relation = 'DEPENDENTS'. NOTE: skip relation='SELF'!",
    "father": "Filter by relationship = 'FATHEROF' AND relation = 'DEPENDENTS'. NOTE: skip relation='SELF'!",
    "mother": "Filter by relationship = 'MOTHEROF' AND relation = 'DEPENDENTS'. NOTE: skip relation='SELF'!",
    "husband": "Filter by relationship = 'HUSBANDOF' AND relation = 'DEPENDENTS'. NOTE: skip relation='SELF'!",
    "male": "Filter by sex = 'M'",
    "female": "Filter by sex = 'F'",
    "men": "Filter by sex = 'M'",
    "women": "Filter by sex = 'F'",

    # ══════════════════════════════════════════════════════
    # NEWBORN (SKIP SELF default)
    # ══════════════════════════════════════════════════════
    "newborn": "Filter by is_newborn = 1 (nbb = 'Y'). NOTE: skip relation='SELF', newborns are dependents!",
    "baby": "Filter by is_newborn = 1. NOTE: skip relation='SELF'!",
    "neonatal": "Filter by age_group = 'NEONATE' (age_year = 0). NOTE: skip relation='SELF'!",
    "infant": "Filter by age_group = 'INFANT' (age 0-1 year). NOTE: skip relation='SELF'!",

    # ── Age groups ──
    "child": "Filter by age_group = 'CHILD' (age 2-10). Likely a dependent.",
    "children": "Filter by age_group = 'CHILD'. Likely a dependent.",
    "adolescent": "Filter by age_group = 'ADOLESCENT' (age 11-18)",
    "young": "Filter by age_group = 'YOUNG_ADULT' (age 19-30)",
    "elderly": "Filter by age_group = 'ELDERLY' (age 60+)",
    "old": "Filter by age_group IN ('PRE_RETIREMENT', 'ELDERLY') (age 51+)",

    # ══════════════════════════════════════════════════════
    # MILITARY CATEGORY (SKIP category default when explicit)
    # ══════════════════════════════════════════════════════
    "officer": "Filter by category = 'OFFICER' or rank_tier = 'OFFICER'. NOTE: skip default category!",
    "officers": "Filter by category = 'OFFICER'",
    "jco": "Filter by category = 'JCO'. NOTE: skip default category!",
    "recruit": "Filter by category = 'RECRUIT'. NOTE: skip default category!",
    "cadet": "Filter by category = 'CADET'. NOTE: skip default category!",
    "civilian": "Filter by category = 'CIVIL'. NOTE: skip default category!",
    "mns": "Filter by category = 'MNS'. NOTE: skip default category!",
    "nursing": "Filter by category = 'MNS' — Military Nursing Service. NOTE: skip default category!",
    "retired": "This database does NOT have a 'retired' category. Only active-duty categories: OR, JCO, OFFICER, RECRUIT, MNS, CADET, CIVIL.",
    "ex servicemen": "This database does NOT have ex-servicemen. Only active-duty categories.",

    # ══════════════════════════════════════════════════════
    # MEDICAL BOARD (SKIP admsn_type default)
    # ══════════════════════════════════════════════════════
    "medical board": "Filter by is_medboard = 1 (admsn_type IN ('RECAT','RMB','IMB','RSMB')). NOTE: skip admsn_type='FRESH'!",
    "invalided": "Filter by disposal = 'INVALIDMNT'",
    "invalidment": "Filter by disposal = 'INVALIDMNT'",
    "recat": "Filter by admsn_type = 'RECAT'. NOTE: skip admsn_type='FRESH'!",
    "fitness": "Look at admsn_type and disposal for medical board outcomes",

    # ══════════════════════════════════════════════════════
    # ADMISSION / DISCHARGE
    # ══════════════════════════════════════════════════════
    "admitted": "Count rows — each row = one admission",
    "admission": "Count rows — each row = one admission",
    "admissions": "Count rows — each row = one admission",
    "discharged": "Filter by disposal IS NOT NULL",
    "sick leave": "Filter by disposal = 'S/L'",
    "transfer": "Filter by admsn_type = 'TRANSFER' or disposal LIKE '%TRANSFER%'. NOTE: skip admsn_type='FRESH'!",
    "transferred": "Filter by is_transfer_in = 1. NOTE: skip admsn_type='FRESH'!",
    "transferred out": "Filter by disposal LIKE '%TRANSFER%' OR disposal LIKE '%TR %' OR disposal LIKE '%TR TO%' — patient transferred OUT to another hospital",
    "transferred in": "Filter by is_transfer_in = 1 — patient transferred IN from another hospital. NOTE: skip admsn_type='FRESH'!",
    "readmitted": "Filter by admsn_type = 'READMITTED'. NOTE: skip admsn_type='FRESH'!",
    "readmission": "Filter by admsn_type = 'READMITTED'. NOTE: skip admsn_type='FRESH'!",
    "absconded": "Filter by disposal = 'ABSCOND'",
    "fresh admission": "Filter by admsn_type = 'FRESH'",
    "referred": "Filter by admsn_type = 'REFERRED'. NOTE: skip admsn_type='FRESH'!",

    # ══════════════════════════════════════════════════════
    # LENGTH OF STAY
    # ══════════════════════════════════════════════════════
    "long stay": "Filter by los_category IN ('LONG', 'VERY_LONG') or los_days > 14",
    "short stay": "Filter by los_category = 'SHORT' (1-3 days)",
    "same day": "Filter by los_category = 'SAME_DAY' (los_days = 0)",
    "chronic": "Filter by los_days > 90",
    "average stay": "Use AVG(los_days) function",
    "average length of stay": "Use AVG(los_days) function",
    "how long": "Use AVG(los_days) or show los_days column",

    # ══════════════════════════════════════════════════════
    # HOSPITAL / COMMAND / GEOGRAPHY
    # ══════════════════════════════════════════════════════
    "hospital": "Group by or filter on medical_unit column",
    "hospitals": "Use GROUP BY medical_unit or SELECT DISTINCT medical_unit",
    "western command": "Filter by command = 'WC'",
    "eastern command": "Filter by command = 'EC'",
    "northern command": "Filter by command = 'NC'",
    "southern command": "Filter by command = 'SC'",
    "south western command": "Filter by command = 'SWC'",
    "central command": "Filter by command = 'CC'",
    "state": "Group by or filter on state_origin column",

    # ══════════════════════════════════════════════════════
    # SEASONAL / TEMPORAL
    # ══════════════════════════════════════════════════════
    "monsoon": "Filter by season = 'MONSOON' (Jul-Sep)",
    "summer": "Filter by season = 'SUMMER' (Apr-Jun)",
    "winter": "Filter by season = 'WINTER' (Dec-Mar)",
    "autumn": "Filter by season = 'AUTUMN' (Oct-Nov)",
    "yearly": "GROUP BY data_year for year-on-year comparison",
    "year wise": "GROUP BY data_year",
    "year on year": "GROUP BY data_year ORDER BY data_year",
    "monthly": "GROUP BY admission_month",
    "month wise": "GROUP BY admission_month ORDER BY admission_month",

    # ══════════════════════════════════════════════════════
    # RELIGION
    # ══════════════════════════════════════════════════════
    "hindu": "Filter by religion = 'HINDU'",
    "muslim": "Filter by religion = 'MUSLIM'",
    "sikh": "Filter by religion = 'SIKH'",
    "christian": "Filter by religion = 'CHRISTIAN'",
    "buddhist": "Filter by religion = 'BUDDHIST'",

    # ══════════════════════════════════════════════════════
    # AGGREGATION PATTERNS
    # ══════════════════════════════════════════════════════
    "average": "Use AVG() function",
    "total": "Use SUM() or COUNT(*)",
    "count": "Use COUNT(*)",
    "maximum": "Use MAX()",
    "minimum": "Use MIN()",
    "trend": "GROUP BY data_year or admission_month ORDER BY data_year/admission_month",
    "top": "ORDER BY target_col DESC LIMIT N",
    "highest": "ORDER BY target_col DESC LIMIT N",
    "lowest": "ORDER BY target_col ASC LIMIT N",
    "most common": "GROUP BY target_col ORDER BY COUNT(*) DESC LIMIT N",
    "distribution": "GROUP BY target_col with COUNT(*)",
    "percentage": "Use CAST(SUM(CASE WHEN condition THEN 1 ELSE 0 END) AS REAL) * 100.0 / COUNT(*)",
    "rate": "Use CAST(SUM(CASE WHEN condition THEN 1 ELSE 0 END) AS REAL) / COUNT(*)",
    "compare": "Use GROUP BY with the comparison dimension",
    "vs": "Use GROUP BY with the comparison dimension",
    "ratio": "Use CAST for numerator/denominator",

    # ══════════════════════════════════════════════════════
    # COMPOSITE DISEASE GROUPS
    # ══════════════════════════════════════════════════════
    "communicable disease": "Filter by icd_chapter IN ('A','B') — Infectious & Parasitic Diseases",
    "communicable diseases": "Filter by icd_chapter IN ('A','B')",
    "non communicable": "Filter by icd_chapter NOT IN ('A','B','S','T','V','W','X','Y','Z') — NCDs",
    "lifestyle disease": "Filter by diagnosis_code1d LIKE 'I10%' OR diagnosis_code1d LIKE 'I25%' OR diagnosis_code1d LIKE 'E11%' OR diagnosis_code1d LIKE 'E66%' OR diagnosis_code1d LIKE 'E78%' — HTN, CAD, DM, Obesity, Dyslipidemia",
    "lifestyle diseases": "Filter by diagnosis_code1d LIKE 'I10%' OR diagnosis_code1d LIKE 'I25%' OR diagnosis_code1d LIKE 'E11%' OR diagnosis_code1d LIKE 'E66%' OR diagnosis_code1d LIKE 'E78%'",
    "pregnancy complication": "Filter by icd_chapter = 'O' AND diagnosis_code1d NOT LIKE 'O80%' AND diagnosis_code1d NOT LIKE 'O81%' — pregnancy complications excluding normal delivery. NOTE: skip relation='SELF'!",
    "complications during pregnancy": "Filter by icd_chapter = 'O' AND diagnosis_code1d NOT LIKE 'O80%'. NOTE: skip relation='SELF'!",
    "total deliveries": "Filter by diagnosis_code1d LIKE 'O80%' OR diagnosis_code1d LIKE 'O81%' OR diagnosis_code1d LIKE 'O82%' OR diagnosis_code1d LIKE 'O84%' OR (is_newborn = 1). NOTE: skip relation='SELF'!",
    "stillbirth": "Filter by disposal = 'S/BIRTH' — stillborn babies. NOTE: skip relation='SELF'!",
}

# ══════════════════════════════════════════════════════════════════
# OVERRIDE DETECTION — Terms that should SKIP default filters
# ══════════════════════════════════════════════════════════════════
SKIP_CATEGORY_DEFAULT = {
    "officer", "officers", "jco", "recruit", "recruits", "cadet", "cadets",
    "mns", "nursing", "civilian", "civil", "retired", "ex servicemen",
}
SKIP_RELATION_DEFAULT = {
    "dependent", "dependents", "family", "family member", "wife", "wives",
    "husband", "son", "daughter", "father", "mother", "children", "child",
    "newborn", "baby", "neonatal", "infant", "nbb",
    "pregnancy", "delivery", "caesarean", "c-section", "normal delivery",
    "maternal mortality", "infant mortality", "neonatal mortality",
    "stillbirth", "total deliveries", "complications during pregnancy",
    "pregnancy complication", "birth weight", "newborn weight",
}
SKIP_ADMSN_TYPE_DEFAULT = {
    "transfer", "transferred", "transferred in", "transferred out",
    "readmitted", "readmission", "found dead", "brought dead",
    "medical board", "recat", "review", "referred", "relapse", "old case",
    "suicide", "self harm", "absconded",
}

# ══════════════════════════════════════════════════════════════════
# COLUMN GROUP KEYWORDS — for Agent 1 column group detection
# ══════════════════════════════════════════════════════════════════
GROUP_KEYWORDS = {
    "provenance": ["year", "source", "data year", "which year", "2021", "2022", "2023", "2024"],
    "hospital": ["hospital", "medical unit", "mh", "location", "city", "command",
                 "eastern", "western", "northern", "southern", "corps", "area"],
    "patient_identity": ["patient", "name", "age", "sex", "gender", "male", "female",
                        "married", "single", "relationship", "self", "dependent",
                        "wife", "son", "daughter", "family", "and number"],
    "newborn": ["newborn", "baby", "neonatal", "birth weight", "nbb", "infant"],
    "military_identity": ["rank", "category", "officer", "jco", "jawan", "sepoy",
                          "havildar", "subedar", "cadet", "recruit", "mns", "civil",
                          "service years", "unit", "personnel", "soldier", "serviceman"],
    "geography": ["station", "formation", "religion", "district", "state", "origin",
                  "hindu", "muslim", "sikh", "christian", "records office", "posting"],
    "admission_discharge": ["admission", "discharge", "admitted", "disposed", "disposal",
                            "length of stay", "los", "transfer", "death", "sick leave",
                            "died", "mortality", "same day", "chronic", "long stay",
                            "fresh", "referred", "medical board", "invalidment",
                            "readmitted", "found dead"],
    "clinical_icd": ["diagnosis", "icd", "disease", "condition", "code", "chapter",
                     "dengue", "malaria", "covid", "tb", "tuberculosis", "diabetes",
                     "hypertension", "cardiac", "heart", "mental", "psychiatric",
                     "injury", "fracture", "cancer", "respiratory", "pneumonia",
                     "infectious", "surgical", "musculoskeletal", "back pain",
                     "alcohol", "depression", "epilepsy", "asthma", "copd",
                     "kidney", "liver", "thyroid", "stroke", "snake bite",
                     "dog bite", "burn", "heat stroke", "cold injury", "frostbite",
                     "altitude", "stress fracture", "training injury",
                     "suicide", "self harm", "poisoning", "lifestyle",
                     "communicable", "pregnancy", "delivery", "caesarean",
                     "maternal", "neonatal", "stillbirth", "complication"],
    "derived_features": ["age group", "season", "monsoon", "summer", "winter",
                         "autumn", "monthly", "yearly", "trend", "rate",
                         "is death", "medboard", "transfer in", "mortality",
                         "mortality rate", "death rate"],
}

logger.info(f"Medical domain dictionary loaded: {len(ABBREVIATIONS)} abbreviations, "
            f"{len(BUSINESS_TERM_HINTS)} business hints, {len(GROUP_KEYWORDS)} groups")
