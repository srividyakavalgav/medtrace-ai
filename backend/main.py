import io
import os
import re
import pytesseract

from datetime import date as Date
from itertools import combinations

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import FastAPI, HTTPException, Request, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from PIL import Image, ImageFilter, ImageOps
from pydantic import BaseModel, Field
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError
from rapidfuzz import fuzz


# ----------------------------------------------------------------
# SETUP
# ----------------------------------------------------------------

TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

if os.path.exists(TESSERACT):
    pytesseract.pytesseract.tesseract_cmd = TESSERACT

MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
MAX_UPLOAD = 10 * 1024 * 1024

app = FastAPI(title="MedTrace AI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

records = MongoClient(
    MONGO_URL,
    serverSelectionTimeoutMS=3000
)["medtrace"]["records"]


@app.exception_handler(ServerSelectionTimeoutError)
async def database_down(request: Request, exc: Exception):
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Database is not running. Start MongoDB and try again."
        }
    )


# ----------------------------------------------------------------
# MEDICINE KNOWLEDGE BASE
# ----------------------------------------------------------------

BRANDS = {
    "amlong": ["amlodipine"],
    "amlip": ["amlodipine"],
    "warf": ["warfarin"],
    "lasix": ["furosemide"],
    "dolo": ["paracetamol"],
    "crocin": ["paracetamol"],
    "calpol": ["paracetamol"],
    "combiflam": ["ibuprofen", "paracetamol"],
    "brufen": ["ibuprofen"],
    "voveran": ["diclofenac"],
    "disprin": ["aspirin"],
    "ecosprin": ["aspirin"],
    "mox": ["amoxicillin"],
    "augmentin": ["amoxicillin", "clavulanic acid"],
    "azithral": ["azithromycin"],
    "cifran": ["ciprofloxacin"],
    "clarithro": ["clarithromycin"],
    "glycomet": ["metformin"],
    "amaryl": ["glimepiride"],
    "telma": ["telmisartan"],
    "losar": ["losartan"],
    "cardace": ["ramipril"],
    "aldactone": ["spironolactone"],
    "atorva": ["atorvastatin"],
    "simvotin": ["simvastatin"],
    "rosuvas": ["rosuvastatin"],
    "clopitab": ["clopidogrel"],
    "isordil": ["isosorbide"],
    "viagra": ["sildenafil"],
    "ultracet": ["tramadol", "paracetamol"],
    "tramazac": ["tramadol"],
    "sertima": ["sertraline"],
    "pantop": ["pantoprazole"],
    "omez": ["omeprazole"],
    "cetzine": ["cetirizine"],
    "allegra": ["fexofenadine"],
    "montair": ["montelukast"],
    "thyronorm": ["levothyroxine"],
}

_generics = {
    ingredient: [ingredient]
    for ingredients in BRANDS.values()
    for ingredient in ingredients
    if ingredient not in BRANDS
}

BRANDS.update(_generics)

SYMPTOMS = [
    "swelling", "fever", "cough", "headache",
    "dizziness", "rash", "nausea", "bleeding",
    "vomiting", "fatigue"
]

ALLERGIES = ["penicillin", "sulfa", "aspirin"]

INTERACTIONS = {
    frozenset(["warfarin", "ibuprofen"]):
        "Higher risk of bleeding",
    frozenset(["warfarin", "aspirin"]):
        "Higher risk of bleeding",
    frozenset(["warfarin", "diclofenac"]):
        "Higher risk of bleeding",
    frozenset(["aspirin", "ibuprofen"]):
        "Higher risk of stomach bleeding",
    frozenset(["clopidogrel", "aspirin"]):
        "Higher risk of bleeding",
    frozenset(["ramipril", "spironolactone"]):
        "Risk of high potassium",
    frozenset(["sildenafil", "isosorbide"]):
        "Risk of severe low blood pressure",
    frozenset(["simvastatin", "clarithromycin"]):
        "Higher statin levels, muscle damage risk",
    frozenset(["simvastatin", "amlodipine"]):
        "Higher simvastatin levels",
    frozenset(["tramadol", "sertraline"]):
        "Risk of serotonin syndrome",
}

FAMILIES = {
    "penicillin": {"amoxicillin"},
    "aspirin": {"aspirin", "ibuprofen", "diclofenac"},
}

CASCADES = [
    ("amlodipine", "swelling", "furosemide"),
]

REFS = {
    "duplicate":
        "Same active ingredient in two medicines can cause overdose (see product label warnings)",
    "interaction":
        "Listed drug-drug interaction (check drug label or DDInter)",
    "allergy":
        "Drug belongs to the allergy's drug class (see drug label)",
    "cascade":
        "Possible prescribing cascade (requires clinician review)",
    "unchecked":
        "This medicine is not in MedTrace's database, so it was NOT checked. Ask the doctor or pharmacist.",
}

LEVEL_ORDER = {
    "high": 0,
    "medium": 1,
    "info": 2
}


# ----------------------------------------------------------------
# EXTRACTION PATTERNS
# ----------------------------------------------------------------

DOSE_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu)\b",
    re.IGNORECASE
)

DATE_ISO = re.compile(
    r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"
)

DATE_DMY = re.compile(
    r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b"
)

DOCTOR = re.compile(
    r"\bDr\.?\s+([A-Za-z]+)",
    re.IGNORECASE
)

FORM_LINE = re.compile(
    r"^\W*(?:\d+\s*[.)]\s*)?"
    r"(?:tab|tabs|tablet|cap|caps|capsule|syp|syrup|inj|injection)"
    r"\b\.?\s*([a-z][a-z\-]+)",
    re.IGNORECASE
)


# ----------------------------------------------------------------
# IMAGE PREPARATION AND OCR
# ----------------------------------------------------------------

def prepare(image):
    """Create enhanced grayscale and threshold image versions."""

    image = ImageOps.exif_transpose(image).convert("L")

    if image.width < 1800:
        scale = 1800 / image.width
        image = image.resize(
            (1800, int(image.height * scale)),
            Image.Resampling.LANCZOS
        )

    image = ImageOps.autocontrast(image)
    sharpened = image.filter(ImageFilter.SHARPEN)

    threshold = image.point(
        lambda pixel: 255 if pixel > 160 else 0
    )

    return [sharpened, threshold]


def load_images(data, filename):
    """Load an image or up to five PDF pages."""

    if filename.lower().endswith(".pdf") or data[:4] == b"%PDF":

        try:
            import fitz
        except ImportError:
            raise HTTPException(
                400,
                "PDF support needs: pip install pymupdf"
            )

        try:
            doc = fitz.open(stream=data, filetype="pdf")
            images = []

            for page in list(doc)[:5]:
                pixmap = page.get_pixmap(dpi=200)

                image = Image.open(
                    io.BytesIO(pixmap.tobytes("png"))
                ).copy()

                images.append(image)

            doc.close()
            return images

        except Exception:
            raise HTTPException(400, "Could not read this PDF.")

    try:
        return [Image.open(io.BytesIO(data)).copy()]
    except Exception:
        raise HTTPException(400, "Could not read this image.")


def run_ocr(images):
    """Try multiple image versions and OCR configurations."""

    ocr_results = []

    for image in images:
        versions = prepare(image)

        configurations = [
            (versions[0], 6),
            (versions[0], 11),
            (versions[1], 6),
            (versions[1], 11)
        ]

        for processed_image, psm in configurations:

            text = pytesseract.image_to_string(
                processed_image,
                config=f"--oem 3 --psm {psm}"
            )

            if text.strip():
                ocr_results.append(text)

    return max(
        ocr_results,
        key=lambda result: len(result.strip()),
        default=""
    )


# ----------------------------------------------------------------
# MEDICINE NORMALIZATION
# ----------------------------------------------------------------

def match_brand(word):
    """Match a known brand or generic medicine."""

    word = word.lower().strip()

    if word in BRANDS:
        return word

    best = None
    score = 0

    if len(word) >= 5:
        for brand in BRANDS:

            if len(brand) >= 5:
                current_score = fuzz.ratio(word, brand)

                if current_score >= 80 and current_score > score:
                    best = brand
                    score = current_score

    return best


def normalize_medicine(value):
    """Convert a medicine entry into a recognized name when possible."""

    value = str(value).lower().strip()

    value = re.sub(
        r"^(?:tab(?:let)?|cap(?:sule)?|syp|syrup|inj(?:ection)?)\s+",
        "",
        value
    )

    value = DOSE_PATTERN.sub("", value)
    value = re.sub(r"\b\d+(?:\.\d+)?\b", "", value)
    value = re.sub(r"\s+", " ", value).strip()

    if not value:
        return ""

    words = re.findall(r"[a-z]+", value)

    for word in words:
        matched = match_brand(word)

        if matched:
            return matched

    return value


def split_medicines(value):

    if isinstance(value, list):
        parts = value
    else:
        parts = str(value).split(",")

    result = []

    for part in parts:
        medicine = normalize_medicine(str(part))

        if medicine and medicine not in result:
            result.append(medicine)

    return result


def split_values(value):
    """Split comma-separated symptoms or allergies."""

    if isinstance(value, list):
        parts = value
    else:
        parts = str(value).split(",")

    result = []

    for part in parts:
        item = str(part).strip().lower()

        if not item:
            continue

        if item in {
            "none", "no", "no allergies",
            "no allergy", "n/a", "na", "nil"
        }:
            continue

        if item not in result:
            result.append(item)

    return result


def make_medicine_detail(value):
    """
    Convert a medicine entry into structured details.
    Example: Dolo 650 mg -> brand, ingredient, dose.
    """

    value = str(value).strip()

    dose_match = DOSE_PATTERN.search(value)
    brand = normalize_medicine(value)

    if not brand:
        return None

    return {
        "brand": brand,
        "ingredients": BRANDS.get(brand, []),
        "dose": dose_match.group().strip() if dose_match else ""
    }


# ----------------------------------------------------------------
# DATE AND DOCTOR EXTRACTION
# ----------------------------------------------------------------

def find_date(text):

    for match in DATE_ISO.finditer(text):
        try:
            return Date(
                int(match[1]),
                int(match[2]),
                int(match[3])
            ).isoformat()
        except ValueError:
            pass

    for match in DATE_DMY.finditer(text):
        try:
            return Date(
                int(match[3]),
                int(match[2]),
                int(match[1])
            ).isoformat()
        except ValueError:
            pass

    return ""


def find_doctor(text):
    """Extract the complete doctor name from prescription text."""

    lines = text.splitlines()

    # First check explicitly labelled Doctor fields.
    for index, line in enumerate(lines):
        match = re.match(
            r"^\s*Doctor\s*:\s*(.*?)\s*$",
            line,
            re.IGNORECASE
        )

        if match:
            name = match.group(1).strip()

            # Doctor name may be on the next line.
            if not name and index + 1 < len(lines):
                name = lines[index + 1].strip()

            if name:
                name = re.sub(
                    r"^Dr\.?\s*",
                    "",
                    name,
                    flags=re.IGNORECASE
                )
                return f"Dr. {name}" if name else ""

    # Check ordinary lines beginning with Dr.
    for line in lines:
        match = re.match(
            r"^\s*Dr\.?\s+([A-Za-z][A-Za-z .'-]*)\s*$",
            line,
            re.IGNORECASE
        )

        if match:
            name = match.group(1).strip()
            return f"Dr. {name}"

    return ""


# ----------------------------------------------------------------
# PRESCRIPTION TEXT EXTRACTION
# ----------------------------------------------------------------

def extract(text):

    medicines = {}
    unknown = []

    allergies = set()
    symptoms = set()

    for line in text.lower().splitlines():

        if "allerg" in line:

            if not any(
                word in line
                for word in [
                    "none", "nil", "no allergy",
                    "no allergies", "n/a"
                ]
            ):

                allergies.update(
                    allergy
                    for allergy in ALLERGIES
                    if allergy in line
                )

            continue

        symptoms.update(
            symptom
            for symptom in SYMPTOMS
            if symptom in line
        )

        dose_match = DOSE_PATTERN.search(line)

        for word in re.findall(r"[a-z]+", line):

            brand = match_brand(word)

            if brand:
                medicines[brand] = {
                    "brand": brand,
                    "ingredients": BRANDS[brand],
                    "dose": dose_match.group() if dose_match else ""
                }

        match = FORM_LINE.match(line)

        if match:

            medicine_name = match[1].lower()

            if (
                len(medicine_name) >= 3
                and match_brand(medicine_name) is None
                and medicine_name not in unknown
            ):
                unknown.append(medicine_name)

    return {
        "medicines": list(medicines.values()),
        "unknown_medicines": unknown,
        "allergies": sorted(allergies),
        "symptoms": sorted(symptoms),
        "date": find_date(text),
        "doctor": find_doctor(text)
    }


# ----------------------------------------------------------------
# ALERT ENGINE
# ----------------------------------------------------------------

def days(a, b):
    return (
        Date.fromisoformat(b["date"])
        - Date.fromisoformat(a["date"])
    ).days


def find_alerts(rows):

    medicines = [
        {
            "brand": brand,
            "ing": set(BRANDS[brand]),
            "date": record["date"],
            "doctor": record["doctor"]
        }
        for record in rows
        for brand in record["medicines"]
        if brand in BRANDS
    ]

    found = {}

    def add(kind, level, title, *sources):

        why = "; ".join(
            f'{source.get("brand", "symptom")} '
            f'({source["doctor"]}, {source["date"]})'
            for source in sources
        )

        found[title] = {
            "kind": kind,
            "level": level,
            "title": title,
            "why": why,
            "ref": REFS[kind]
        }

    # Medicines prescribed within 90 days may have been taken together.

    for a, b in combinations(medicines, 2):

        if abs(days(a, b)) > 90:
            continue

        if a["brand"] == b["brand"] and a["doctor"] == b["doctor"]:
            continue

        for ingredient in a["ing"] & b["ing"]:

            add(
                "duplicate",
                "medium",
                f"Possible duplicate: {ingredient}",
                a,
                b
            )

        for x in a["ing"]:
            for y in b["ing"]:

                pair = frozenset([x, y])

                if pair in INTERACTIONS:

                    add(
                        "interaction",
                        "high",
                        f"{x} + {y}: {INTERACTIONS[pair]}",
                        a,
                        b
                    )

    # Allergy checks

    for record in rows:
        for allergy in record["allergies"]:
            for medicine in medicines:

                if medicine["ing"] & FAMILIES.get(allergy, set()):

                    add(
                        "allergy",
                        "high",
                        f"{allergy} allergy conflicts with {medicine['brand']}",
                        {
                            **record,
                            "brand": f"{allergy} allergy listed"
                        },
                        medicine
                    )

    # Possible prescribing cascade checks

    for cause, symptom, treatment in CASCADES:
        for a in medicines:

            if cause not in a["ing"]:
                continue

            for record in rows:

                if (
                    symptom not in record["symptoms"]
                    or not 0 < days(a, record) <= 90
                ):
                    continue

                for medicine in medicines:

                    if (
                        treatment in medicine["ing"]
                        and 0 <= days(record, medicine) <= 90
                    ):

                        add(
                            "cascade",
                            "medium",
                            f"Possible cascade: {cause}, {symptom}, {treatment}",
                            a,
                            {
                                **record,
                                "brand": f"{symptom} reported"
                            },
                            medicine
                        )

    # Unknown medicines must never be silently ignored.

    for record in rows:

        unknown = [
            medicine
            for medicine in record["medicines"]
            if medicine not in BRANDS
        ]

        if unknown:

            title = f"Not checked: {', '.join(unknown)}"

            found[title] = {
                "kind": "unchecked",
                "level": "info",
                "title": title,
                "why": f'{record["doctor"]}, {record["date"]}',
                "ref": REFS["unchecked"]
            }

    return sorted(
        found.values(),
        key=lambda alert: LEVEL_ORDER[alert["level"]]
    )


# ----------------------------------------------------------------
# API MODELS
# ----------------------------------------------------------------

class MedicineDetail(BaseModel):
    brand: str
    ingredients: list[str] = Field(default_factory=list)
    dose: str = ""


class Record(BaseModel):
    date: Date
    doctor: str
    medicines: str = ""
    medicine_details: list[MedicineDetail] = Field(default_factory=list)
    allergies: str = ""
    symptoms: str = ""


class ManualPrescription(BaseModel):
    text: str


# ----------------------------------------------------------------
# DATABASE HELPERS
# ----------------------------------------------------------------

def clean(doc):

    data = dict(doc)

    data["id"] = str(data.pop("_id"))

    data["medicines"] = split_medicines(
        data.get("medicines", [])
    )

    data["allergies"] = split_values(
        data.get("allergies", [])
    )

    data["symptoms"] = split_values(
        data.get("symptoms", [])
    )

    # Read saved medicine details. Older records may not have this field.

    saved_details = data.get("medicine_details", [])

    details = []

    for item in saved_details:
        brand = normalize_medicine(item.get("brand", ""))

        if brand:
            details.append({
                "brand": brand,
                "ingredients": item.get(
                    "ingredients",
                    BRANDS.get(brand, [])
                ),
                "dose": item.get("dose", "")
            })

    # Provide basic details for older records.

    existing_brands = {
        item["brand"] for item in details
    }

    for brand in data["medicines"]:
        if brand not in existing_brands:
            details.append({
                "brand": brand,
                "ingredients": BRANDS.get(brand, []),
                "dose": ""
            })

    data["medicine_details"] = details

    data["unknown"] = [
        medicine
        for medicine in data["medicines"]
        if medicine not in BRANDS
    ]

    return data


def all_rows():

    return [
        clean(document)
        for document in records.find({}).sort("date", 1)
    ]


# ----------------------------------------------------------------
# HOME
# ----------------------------------------------------------------

@app.get("/")
def home():

    return {
        "message": "MedTrace backend is running"
    }


# ----------------------------------------------------------------
# METHOD 1: IMAGE OR PDF UPLOAD
# ----------------------------------------------------------------

@app.post("/upload")
async def upload(file: UploadFile = File(...)):

    data = await file.read()

    if len(data) > MAX_UPLOAD:
        raise HTTPException(
            400,
            "File is too large (maximum 10 MB)."
        )

    try:

        images = load_images(
            data,
            file.filename or ""
        )

        text = run_ocr(images)

    except HTTPException:
        raise

    except pytesseract.TesseractNotFoundError:
        raise HTTPException(
            500,
            "Tesseract OCR is not installed or its path is wrong."
        )

    except Exception:
        raise HTTPException(
            400,
            "Could not read this file. Try a clearer image or PDF."
        )

    result = extract(text)

    if not text.strip():
        result["warning"] = (
            "No text was found. Try a clearer or larger image."
        )

    return {
        "text": text,
        **result
    }


# ----------------------------------------------------------------
# METHOD 2: MANUAL TEXT ENTRY
# ----------------------------------------------------------------

@app.post("/manual-extract")
def manual_extract(prescription: ManualPrescription):

    text = prescription.text.strip()

    if not text:
        raise HTTPException(
            400,
            "Please enter prescription text."
        )

    if len(text) > 20000:
        raise HTTPException(
            400,
            "Prescription text is too long."
        )

    result = extract(text)

    if not (
        result["date"]
        or result["doctor"]
        or result["medicines"]
        or result["symptoms"]
        or result["allergies"]
    ):
        raise HTTPException(
            400,
            "Could not extract prescription details. Please check the text."
        )

    return {
        "text": text,
        **result
    }


# ----------------------------------------------------------------
# SAVE PRESCRIPTION RECORD
# ----------------------------------------------------------------

@app.post("/records")
def save(record: Record):

    data = record.model_dump(mode="json")

    data["doctor"] = data["doctor"].strip()

    if not data["doctor"]:
        raise HTTPException(
            400,
            "Doctor name is required."
        )

    # Build structured medicine details from supplied details.

    details = []

    for item in data["medicine_details"]:

        brand = normalize_medicine(item["brand"])

        if not brand:
            continue

        details.append({
            "brand": brand,
            "ingredients": (
                item["ingredients"]
                or BRANDS.get(brand, [])
            ),
            "dose": item["dose"].strip()
        })

    # Also extract details from the medicines text.
    # This keeps the old request format compatible.

    for entry in str(data["medicines"]).split(","):

        detail = make_medicine_detail(entry)

        if not detail:
            continue

        existing = next(
            (
                item for item in details
                if item["brand"] == detail["brand"]
            ),
            None
        )

        if existing:
            if detail["dose"]:
                existing["dose"] = detail["dose"]
        else:
            details.append(detail)

    medicine_names = []

    for item in details:
        if item["brand"] not in medicine_names:
            medicine_names.append(item["brand"])

    data["medicines"] = medicine_names
    data["medicine_details"] = details

    data["allergies"] = split_values(
        data["allergies"]
    )

    data["symptoms"] = split_values(
        data["symptoms"]
    )

    if not (
        data["medicines"]
        or data["allergies"]
        or data["symptoms"]
    ):
        raise HTTPException(
            400,
            "Add at least one medicine, allergy or symptom."
        )

    records.insert_one(data)

    return {
        "saved": True,
        "medicines_saved": len(data["medicine_details"])
    }


# ----------------------------------------------------------------
# PATIENT TIMELINE
# ----------------------------------------------------------------

@app.get("/timeline")
def timeline():

    rows = all_rows()

    return {
        "records": rows,
        "alerts": find_alerts(rows)
    }


# ----------------------------------------------------------------
# PATIENT SUMMARY
# ----------------------------------------------------------------

@app.get("/summary")
def summary():

    rows = all_rows()
    alerts = find_alerts(rows)

    lines = [
        "MEDTRACE AI - PATIENT SUMMARY",
        f"Generated: {Date.today().isoformat()}",
        "For doctor review only. Not a diagnosis.",
        "",
        f"ALERTS ({len(alerts)})"
    ]

    if not alerts:
        lines.append("None")

    for alert in alerts:

        lines += [
            f"[{alert['level'].upper()}] {alert['title']}",
            f"   Why: {alert['why']}",
            f"   Source: {alert['ref']}"
        ]

    lines += [
        "",
        "TIMELINE"
    ]

    for record in rows:

        line = (
            f"{record['date']}  {record['doctor']}: "
            + (", ".join(record["medicines"]) or "no medicines")
        )

        # Include dosage information in the summary.

        dose_details = [
            f"{item['brand']} {item['dose']}".strip()
            for item in record["medicine_details"]
            if item["dose"]
        ]

        if dose_details:
            line += " | Doses: " + ", ".join(dose_details)

        if record["symptoms"]:
            line += (
                " | Symptoms: "
                + ", ".join(record["symptoms"])
            )

        if record["allergies"]:
            line += (
                " | Allergies: "
                + ", ".join(record["allergies"])
            )

        lines.append(line)

    return {
        "text": "\n".join(lines)
    }


# ----------------------------------------------------------------
# SEED DEMO DATA
# ----------------------------------------------------------------

@app.post("/seed")
def seed():

    records.delete_many({})

    records.insert_many([
        {
            "date": "2026-01-10",
            "doctor": "Dr. A",
            "medicines": ["amlong", "warf"],
            "medicine_details": [],
            "allergies": ["penicillin"],
            "symptoms": []
        },
        {
            "date": "2026-03-05",
            "doctor": "Dr. B",
            "medicines": ["lasix", "dolo"],
            "medicine_details": [],
            "allergies": [],
            "symptoms": ["swelling"]
        },
        {
            "date": "2026-03-08",
            "doctor": "Dr. C",
            "medicines": ["combiflam", "mox"],
            "medicine_details": [],
            "allergies": [],
            "symptoms": []
        }
    ])

    return {
        "seeded": True
    }


# ----------------------------------------------------------------
# DELETE ONE RECORD
# ----------------------------------------------------------------

@app.delete("/records/{record_id}")
def delete_one(record_id: str):

    try:
        object_id = ObjectId(record_id)

    except InvalidId:
        raise HTTPException(
            400,
            "Invalid record id."
        )

    result = records.delete_one({
        "_id": object_id
    })

    if result.deleted_count == 0:
        raise HTTPException(
            404,
            "Record not found."
        )

    return {
        "deleted": True
    }


# ----------------------------------------------------------------
# DELETE ALL RECORDS
# ----------------------------------------------------------------

@app.delete("/records")
def reset():

    records.delete_many({})

    return {
        "cleared": True
    }