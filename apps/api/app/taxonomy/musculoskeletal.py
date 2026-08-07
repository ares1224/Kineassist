"""Taxonomie musculosquelettique et générale (section 14) — troisième axe de
l'acquisition documentaire, après le vestibulaire et la neurologie.
"""

from __future__ import annotations

from app.taxonomy.models import TaxonomyCategory, TaxonomyTerm

SUBSPECIALTY = "musculoskeletal"

_REGIONS = [
    ("cervical_spine", "Rachis cervical", "Cervical spine", ("cervical spine", "neck pain", "rachis cervical", "cervicalgie")),
    ("thoracic_spine", "Rachis thoracique", "Thoracic spine", ("thoracic spine", "rachis thoracique")),
    ("low_back_pain", "Lombalgie", "Low back pain", ("low back pain", "lumbar spine", "lombalgie")),
    ("shoulder", "Épaule", "Shoulder", ("shoulder pain", "shoulder impingement", "épaule")),
    ("elbow", "Coude", "Elbow", ("elbow pain", "tennis elbow", "coude")),
    ("wrist", "Poignet", "Wrist", ("wrist pain", "poignet")),
    ("hand", "Main", "Hand", ("hand rehabilitation", "main")),
    ("hip", "Hanche", "Hip", ("hip pain", "hip osteoarthritis", "hanche")),
    ("knee", "Genou", "Knee", ("knee pain", "knee osteoarthritis", "genou")),
    ("ankle", "Cheville", "Ankle", ("ankle sprain", "cheville")),
    ("foot", "Pied", "Foot", ("foot pain", "plantar fasciitis", "pied")),
]

_DOMAINS = [
    ("traumatology", "Traumatologie", "Trauma rehabilitation", ("trauma rehabilitation", "traumatologie")),
    ("orthopedics", "Orthopédie", "Orthopedics", ("orthopedic rehabilitation", "orthopédie")),
    ("postoperative", "Postopératoire", "Postoperative rehabilitation",
     ("postoperative rehabilitation", "post-surgical rehabilitation", "postopératoire")),
    ("rheumatology", "Rhumatologie", "Rheumatology", ("rheumatoid arthritis", "rhumatologie")),
    ("persistent_pain", "Douleur persistante", "Persistent/chronic pain",
     ("chronic pain", "persistent pain", "douleur persistante", "douleur chronique")),
    ("tendinopathy", "Tendinopathies", "Tendinopathy", ("tendinopathy", "tendinitis", "tendinopathie")),
    ("muscle_injury", "Lésions musculaires", "Muscle injury", ("muscle injury", "muscle strain", "lésion musculaire")),
    ("sprains", "Entorses", "Sprains", ("ankle sprain", "ligament sprain", "entorse")),
    ("fractures", "Fractures", "Fractures", ("fracture rehabilitation", "fracture")),
    ("osteoarthritis", "Arthrose", "Osteoarthritis", ("osteoarthritis", "arthrose")),
    ("arthroplasty", "Arthroplasties", "Arthroplasty", ("arthroplasty", "joint replacement", "arthroplastie")),
    ("ligament_reconstruction", "Ligamentoplasties", "Ligament reconstruction",
     ("ligament reconstruction", "acl reconstruction", "ligamentoplastie")),
    ("sports_rehab", "Sport", "Sports rehabilitation", ("sports rehabilitation", "return to sport", "rééducation sportive")),
    ("cardiorespiratory", "Cardiorespiratoire", "Cardiorespiratory rehabilitation",
     ("cardiorespiratory rehabilitation", "pulmonary rehabilitation", "cardiorespiratoire")),
    ("pediatrics_msk", "Pédiatrie", "Pediatric physiotherapy", ("pediatric physiotherapy", "pédiatrie")),
    ("geriatrics_msk", "Gériatrie", "Geriatric physiotherapy", ("geriatric physiotherapy", "gériatrie")),
    ("pelvic_health", "Pelvi-périnéologie", "Pelvic health physiotherapy",
     ("pelvic floor rehabilitation", "pelvic health physiotherapy", "pelvi-périnéologie")),
    ("oncology_rehab", "Oncologie", "Oncology rehabilitation", ("oncology rehabilitation", "cancer rehabilitation", "oncologie")),
    ("lymphology", "Lymphologie", "Lymphedema management", ("lymphedema management", "lymphologie")),
    ("critical_care_rehab", "Réanimation", "Critical care rehabilitation",
     ("critical care rehabilitation", "icu rehabilitation", "réanimation")),
    ("amputation_rehab", "Amputations", "Amputation rehabilitation", ("amputation rehabilitation", "amputation")),
    ("burns_rehab", "Brûlologie", "Burns rehabilitation", ("burn rehabilitation", "brûlologie")),
    ("hand_therapy", "Rééducation de la main", "Hand therapy", ("hand therapy", "rééducation de la main")),
    ("maxillofacial", "Maxillo-facial", "Maxillofacial rehabilitation",
     ("maxillofacial rehabilitation", "temporomandibular", "maxillo-facial")),
]

MUSCULOSKELETAL_TERMS: list[TaxonomyTerm] = [
    *[TaxonomyTerm(id_, fr, en, TaxonomyCategory.ANATOMY_PHYSIOLOGY, SUBSPECIALTY, kw) for id_, fr, en, kw in _REGIONS],
    *[TaxonomyTerm(id_, fr, en, TaxonomyCategory.PATHOLOGY, SUBSPECIALTY, kw) for id_, fr, en, kw in _DOMAINS],
]

COVERAGE_TOPICS: tuple[str, ...] = (
    "low_back_pain", "cervical_spine", "shoulder", "knee", "ankle", "osteoarthritis",
    "tendinopathy", "sports_rehab", "postoperative", "cardiorespiratory", "geriatrics_msk",
)
