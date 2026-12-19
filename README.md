# MedTrace AI

**Each doctor sees one prescription. MedTrace sees the whole patient.**

MedTrace AI reads prescriptions from different doctors, builds one patient timeline and raises explainable alerts for doctor review. It is a decision-support prototype, **not a diagnosis tool**.

## Problem

Patients often visit several hospitals and receive different prescriptions. Their medicines, symptoms and allergies end up scattered across papers and apps, so no single doctor sees the full picture. This makes it easy to miss duplicate medicines, dangerous combinations, allergy conflicts and side effects that are mistaken for new diseases.

## Solution

1. The user uploads a prescription image.
2. OCR and text processing extract medicines, symptoms and allergies.
3. The user confirms the extracted details, so OCR mistakes do not reach the analysis.
4. All records are merged into one timeline.
5. A rule engine raises alerts, each with the records that caused it and a source.

## Alert Types

| Alert | Example |
|---|---|
| Duplicate ingredient | Dolo 650 and Combiflam both contain paracetamol |
| Drug interaction | Warfarin + ibuprofen: higher bleeding risk |
| Allergy conflict | Penicillin allergy with amoxicillin (Mox) |
| Possible prescribing cascade | Amlodipine, then ankle swelling, then furosemide |

The cascade alert is the "hidden connection" in our title: a side effect of one doctor's medicine may be treated by another doctor with a new medicine.

## Why Rules and Not a Black-Box ML Model?

Medication safety needs explanations. Every alert shows **why** it fired (which medicine, which doctor, which date) and **a source**. AI is used to read documents, and the risk logic stays transparent and checkable by a clinician.

## Tech Stack

- **Backend:** Python, FastAPI
- **OCR:** Tesseract OCR, Pytesseract
- **Medicine Name Matching:** RapidFuzz
- **Database:** MongoDB
- **Frontend:** React, Vite

## How to Run

**Requirements:** Python 3.10+, Node.js, MongoDB Community Server (running), Tesseract OCR.

### Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

### Frontend (open a new terminal)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and click **Load demo data**.

### Run Evaluation

```bash
cd backend
python evaluate.py
```

## Evaluation

We wrote **23 test cases** covering duplicates, interactions, allergies, cascades, wrong ordering of events, and records too far apart in time.

**Result:** Update with your latest actual numbers:
- Total test cases: [FILL IN]
- Fully correct cases: [FILL IN]
- Missed alerts: [FILL IN]
- False alarms: [FILL IN]

**Note:** These cases were written by the team, so this tests that the rules behave as designed. It is not a clinical validation.

## Screenshots

Add screenshots of the following:

1. Prescription upload screen.
2. Medication alerts screen.
3. Patient health timeline screen.

## Limitations

- Only a small set of about 40 medicines, 10 interactions and 1 cascade pattern is included.
- OCR works best on printed prescriptions, and handwritten ones are not supported yet.
- Medicines prescribed within 90 days of each other are assumed to be taken together.
- Doses and patient age or weight are not yet considered.
- Rule contents come from public drug information and must be reviewed by a clinician before any real use.
- Demo data is entirely made up. No real patient data is used.

## Future Work

- Larger drug database (for example DDInter).
- Handwriting OCR.
- Dose checks.
- Medical report and lab result parsing.
- Hospital record integration.
- Clinician review of all rules.

## Team

1. **Srividya Kavalgav** – Backend Development
2. **Madhusri** – Frontend Development

## Safety Disclaimer

MedTrace AI is an informational decision-support prototype. It flags potential medication risks for healthcare professional review. It does not diagnose diseases, prescribe medicines, or recommend starting, stopping, or changing treatment.
