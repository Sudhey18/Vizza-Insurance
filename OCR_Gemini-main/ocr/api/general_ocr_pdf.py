import fitz 
import random
import google.generativeai as genai
import requests
import io
from PyPDF2 import PdfReader
import json
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponseServerError
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from datetime import datetime
import os
import traceback
import re
import logging
logging.getLogger("PyPDF2").setLevel(logging.ERROR)
from dotenv import load_dotenv
# API_KEYS = [
#     "AIzaSyBSQSRcRoCl-HffcvrMWv5ZIWAq6YC-LzI",
#     "AIzaSyDclZFwCG6wDISJPZM-lLh2x6fYZAC_Zs8",
#     "AIzaSyDNA-OFLtXhYdsmXukkoRfZ0s4OZsPMRSQ",
#     "AIzaSyDGsrx8t05s4bPwBSey_BHAaZVmCTjLSSc"
# ]

load_dotenv()  

API_KEYS = os.getenv("GOOGLE_API_KEYS", "").split(",")
MODELS = [
    "models/gemini-2.5-pro",
    "models/gemini-2.5-flash",
    "models/gemini-2.5-pro-preview-03-25",
    "models/gemini-2.5-pro-preview-05-06",
    "models/gemini-2.5-pro-preview-06-05",
    "models/gemini-2.0-pro-exp",
    "models/gemini-2.5-flash-lite-preview-06-17"
]
MODEL_CONFIG = {
    "temperature": 0.0,
    "top_p": 1.0,
    "top_k": 40,
    "max_output_tokens": 50000,
}

current_api_key = random.choice(API_KEYS)
genai.configure(api_key=current_api_key)

#API KEY rotation logic
def rotate_api_key():
    """Rotate to the next available API key."""
    global current_api_key
    available_keys = [key for key in API_KEYS if key != current_api_key]

    if not available_keys:
        print("🚫 No alternate API keys available to rotate.")
        return

    new_api_key = random.choice(available_keys)
    current_api_key = new_api_key
    genai.configure(api_key=new_api_key)


total_tokens_used = 0
def gemini_output(pdf_text, DEFAULT_INSTRUCTION, system_instruction, model_name=None, retries=5, initial_delay=5):
    global total_tokens_used
    """Generates AI response using Gemini models with model preference and fallback on rate limits."""

    selected_model = model_name if model_name else "models/gemini-2.5-pro"
    print(f"🚀 Using model: {selected_model}")
    delay = initial_delay
    attempt = 0

    while attempt < retries:
        try:
            model = genai.GenerativeModel(model_name=selected_model, generation_config=MODEL_CONFIG)
            response = model.generate_content(f"{DEFAULT_INSTRUCTION}\n{system_instruction}\n{pdf_text}")

            # Count tokens used
            if hasattr(response, "token_usage"):
                total_tokens_used += response.token_usage.total_tokens
            elif hasattr(response, "usage"):
                total_tokens_used += response.usage.total_tokens

            # Safely access response text
            if hasattr(response, "text"):
                return response.text
            elif hasattr(response, "parts") and response.parts:
                return response.parts[0].text
            else:
                # ⚠️ Log empty or malformed response
                print("⚠️ Empty or malformed response from Gemini:")
                print("Full response object:", response)
                print("Finish reason (if available):", getattr(response, 'finish_reason', 'N/A'))
                return "🚨 Request failed: No text content returned by the model."

        except Exception as e:
            error_msg = str(e)
            if "429" in error_msg:
                # Retry with another model if rate-limited
                remaining_models = [m for m in MODELS if m != selected_model]
                if not remaining_models:
                    attempt += 1
                    continue
                selected_model = random.choice(remaining_models)
            else:
                print("🛑 Non-rate-limit error occurred. Aborting.")
                print("Error details:", error_msg)
                return f"🚨 Request failed: {error_msg}"

        attempt += 1

    return "🚨 All attempts failed due to repeated rate limits or errors."


PRODUCT_LIST = [
    "PERSONAL ACCIDENT INSURANCE",
    "BUSINESS INTERRUPTION - FIRE LOSS OF PROFIT / CONSEQUENTIAL LOSS OF PROFIT",
    "EMPLOYEES COMPENSATION / WORKMEN COMPENSATION (WC) INSURANCE POLICY / EMPLOYERS LIABILITY POLICY",
    "BURGLARY INSURANCE (SINGLE LOCATION AND MULTIPLE LOCATION)",
    "EVENT INSURANCE",
    "INDUSTRIAL ALL RISK INSURANCE (IAR)",
    "SPECIAL CONTINGENCY POLICY",
    "MARINE POLICY",
    "MARINE CARGO POLICY",
    "MARINE HULL INSURANCE",
    "GROUP MEDICAL INSURANCE / GROUP HEALTH INSURANCE (GMC)",
    "HOUSE HOLDERS INSURANCE POLICY / DWELLING / GRIHA RAKSHA",
    "GROUP PERSONAL ACCIDENT INSURANCE",
    "SHOPKEEPERS / PACKAGE INSURANCE",
    "CONTRACTORS PLANT AND MACHINERY POLICY",
    "ELECTRONIC EQUIPMENT INSURANCE POLICY (EEI)",
    "BOILER AND PRESSURE PLANT INSURANCE",
    "MBD - MACHINERY BREAKDOWN INSURANCE",
    "PORTABLE ALL RISK",
    "AVAIATION INSURANCE",
    "ADVANCE LOSS OF PROFIT INSURANCE (ALOP)",
    "CONTRACTORS ALL RISK INSURANCE (CAR)",
    "ERECTION ALL RISKS / STORAGE CUM ERECTION INSURANCE POLICY (EAR)",
    "CARRIERS LEGAL LIABILITY",
    "FIDELITY GUARANTEE(UNNAMED(FLOATING)) INSURANCE",
    "PLATE GLASS (STANDALONE) INSURANCE",
    "GOLFERS INDEMNITY POLICY",
    "TRAVEL INSURANCE",
    "GROUP OVERSEAS TRAVEL INSURANCE",
    "MONEY INSURANCE",
    "PRODUCT LIABILITY INSURANCE",
    "PROFESSIONAL INDEMNITY OTHERS INSURANCE BROKING FIRM POLICY",
    "CGL - COMMERCIAL GENERAL LIABILITY",
    "CATTLE INSURANCE",
    "DIRECTORS AND OFFICERS LIABILITY INSURANCE",
    "PUBLIC LIABILITY (INDUSTRIAL / NON INDUSTRIAL RISKS) INSURANCE",
    "BANKERS INDEMNITY POLICY",
    "JEWELLERS BLOCK INDEMNITY",
    "NEON SIGN BOARD INSURANCE",
    "GROUP DOMESTIC TRAVEL POLICY",
    "DENTAL INSURANCE",
    "MARINE CUM ERECTION RISK INSURANCE (MCE)",
    "STANDARD FIRE AND SPECIAL PERILS POLICY",
    "STAR GROUP OPD CARE - TOOTHLENS",
    "Testing"
]


# PDF_BASE_URL = r"D:/OCR_General/project/sample_files/test_files/" 
# BASE_URL = "https://erpproject.blr1.digitaloceanspaces.com/live/general_datasheet/"


# PDF to Image Conversion (using PyMuPDF) 
def pdf_to_images_pymupdf(pdf_content, output_folder="output_images/"):
    os.makedirs(output_folder, exist_ok=True)
    doc = fitz.open(stream=pdf_content, filetype="pdf")
    image_paths = []
    for page_num in range(len(doc)):
        pix = doc[page_num].get_pixmap()
        image_path = os.path.join(output_folder, f"page_{page_num + 1}.png")
        pix.save(image_path)
        image_paths.append(image_path)
    return image_paths

import io
import requests
from PyPDF2 import PdfReader
import io
import requests
from PyPDF2 import PdfReader

# PDF text extraction (using PyPDF2)
def extract_text_from_pdf(source):
    try:
        if isinstance(source, bytes):
            # Handle raw PDF bytes
            pdf_file = io.BytesIO(source)
        elif isinstance(source, str) and (source.startswith("http://") or source.startswith("https://")):
            # Handle remote PDF URL
            response = requests.get(source)
            response.raise_for_status()
            pdf_file = io.BytesIO(response.content)
        else:
            raise ValueError("PDF source must be bytes or a URL string.")

        reader = PdfReader(pdf_file)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        return text.strip()

    except Exception as e:
        raise Exception(f"Failed to extract PDF text: {e}")

# Upload image to Gemini and extract structured text (OCR)
def upload_image_to_gemini(image_path):
    import google.generativeai as genai
    genai.configure(api_key=os.getenv("GOOGLE_API_KEY"))
    gemini_model = genai.GenerativeModel("models/gemini-2.5-flash")

    with open(image_path, "rb") as img_file:
        img_data = img_file.read()

    response = gemini_model.generate_content(
        contents=[
            "You are an advanced OCR system. Extract and format the text from this image while preserving structure (line breaks, paragraphs, lists). If any text is unreadable, mark it as [unreadable].",
            {"mime_type": "image/png", "data": img_data}
        ]
    )

    return response.text if response and response.text else "[No text extracted]"

def extract_text_using_gemini(pdf_content):
    combined_text = ""
    output_folder = "output_images/"
    image_paths = pdf_to_images_pymupdf(pdf_content, output_folder)

    for image_path in image_paths:
        try:
            text = upload_image_to_gemini(image_path)
            combined_text += text + "\n"
        except Exception as e:
            print(f"Gemini OCR extraction failed for {image_path}: {e}")
        finally:
            if os.path.exists(image_path):
                os.remove(image_path)

    return combined_text
  
CORPORATE_KEY_ORDER = [
    "Insurance_Company_Name",
    "Product_Name",
    "Business_Category",
    "Insurance_Company_Branch",
    "Type_of_Client",  # Will always be "corporate"
    "Name_of_the_Organization",
    "Company_GST_Number",
    "PAN",
    "Email",
    "Mobile",
    "Policy_Term_Tenure_Type",
    "Policy_Term_Tenure",
    "Frequency",
    "Terrorism_Premium",
    "Total_Premium_With_Tax_Collected_Premium",
    "GST_Percentage",
    "Total_Sum_Insured",
    "Policy_No",
    "Re_Enter_Policy_No",
    "Issued_Date",
    "Risk_Start_Date",
    "Risk_End_Date",
    "Customer_Name",
    "Mobile_Number",
    "Email",
    "State",
    "Address",
    "Uploaded_Date",
    "Vizza_code",
    "Vizza_name"
]

INDIVIDUAL_KEY_ORDER = [
    "Insurance_Company_Name",
    "Product_Name",
    "Business_Category",
    "Insurance_Company_Branch",
    "Type_of_Client",  # Will always be "individual"
    "Proposer_First_Name",
    "Proposer_Middle_Name",
    "Proposer_Last_Name",
    "Proposer_Gender",
    "Proposer_DOB",
    "Email",
    "Mobile",
    "PAN",
    "Aadhar_Number",
    "Permanent_Address",
    "Occupation",
    "Annual_Income",
    "Policy_Term_Tenure_Type",
    "Policy_Term_Tenure",
    "Frequency",
    "Terrorism_Premium",
    "Total_Premium_With_Tax_Collected_Premium",
    "GST_Percentage",
    "Total_Sum_Insured",
    "Policy_No",
    "Re_Enter_Policy_No",
    "Issued_Date",
    "Risk_Start_Date",
    "Risk_End_Date",
    "Customer_Name",
    "Mobile_Number",
    "Email",
    "State",
    "Address",
    "Uploaded_Date",
    "Vizza_code",
    "Vizza_name"
]

# Remove markdown formatting from Gemini's JSON output
def clean_gemini_response(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[len("```json"):].strip()
    if cleaned.startswith("```"):
        cleaned = cleaned[len("```"):].strip()
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3].strip()
    return cleaned

COMPANY_INSTRUCTIONS = {
        
    "IFFCO TOKIO GENERAL INSURANCE COMPANY LIMITED":(),
    "LIBERTY GENERAL INSURANCE COMPANY LIMITED":(),
    "SHRIRAM GENERAL INSURANCE COMPANY LIMITED":(),
    "RELIANCE GENERAL INSURANCE COMPANY LIMITED":(),
    "DHFL GENERAL INSURANCE COMPANY LIMITED":(),
    "GO DIGIT GENERAL INSURANCE COMPANY LIMITED":
    ("Additional details."
            "Find the Insurance_Company_Branch using the address field in the pdf."
            "For PAN the value should be extracted from keyword PAN."),
    "EDELWEISS GENERAL INSURANCE COMPANY LIMITED":(),
    "KOTAK MAHINDRA GENERAL INSURANCE COMPANY LIMITED":(),
    "ROYAL SUNDARAM GENERAL INSURANCE COMPANY LIMITED":(),
    "THE NEW INDIA ASSURANCE COMPANY LIMITED":(),
    "TATA AIG GENERAL INSURANCE COMPANY LIMITED":(),
    "NATIONAL INSURANCE COMPANY LIMITED":(),
    "UNIVERSAL SOMPO GENERAL INSURANCE COMPANY LIMITED":(),
    "AGRICULTURE INSURANCE COMPANY OF INDIA COMPANY LIMITED":(),
    "ACKO GENERAL INSURANCE COMPANY LIMITED":(),
    "SBI GENERAL INSURANCE COMPANY LIMITED":(),
    "BHARTI AXA GENERAL INSURANCE COMPANY LIMITED":(),
    "MAGMA HDI GENERAL INSURANCE COMPANY LIMITED":(),
    "HDFC ERGO GENERAL INSURANCE COMPANY LIMITED":(),
    "UNITED INDIA INSURANCE COMPANY LIMITED":
    ("Additional details."
            "Insurance_Company_Branch should be only the single city name from the address field."
            "For Policy_Issurance_Date it should take the date with the keyword Date of Proposal and Declaration."
            "For corporate client the Customer_Address should take the address below the Insured Name."
            "For Total_Sum_Insured it should take the value from the keyword Total Sum Insured(₹)."),
    "THE ORIENTAL INSURANCE COMPANY LIMITED":(),
    "CHOLAMANDALAM MS GENERAL INSURANCE COMPANY LIMITED":
    ("Additional details."
            "For Policy_Issurance_Date the value must be in the keyword Premium Receipt Date."
            "If Product_Name contains 'Burglary Policy Schedule', set Product_Name = 'BURGLARY INSURANCE (SINGLE LOCATION AND MULTIPLE LOCATION)'."),
    "RAHEJA QBE GENERAL INSURANCE COMPANY LIMITED":(),
    "STAR HEALTH ALLIED INSURANCE COMPANY LIMITED":(),
    "APOLLO MUNICH HEALTH INSURANCE COMPANY LIMITED":(),
    "CARE HEALTH INSURANCE COMPANY LIMITED":
    ("Additional details."
            "For Total_Sum_Insured it should take the value from the keyword AOY."),
    "CIGNA TTK HEALTH INSURANCE COMPANY LIMITED":(),
    "ADITYA BIRLA HEALTH INSURANCE COMPANY LIMITED":(),
    "NIVA BUPA HEALTH INSURANCE COMPANY LIMITED":(),
    "BAJAJ ALLIANZ GENERAL INSURANCE COMPANY LIMITED":
    ("Additional details."
            "Total_Sum_Insured it should take the value from the keyword Total Wages."),
    "ICICI LOMBARD GENERAL INSURANCE COMPANY LIMITED":
    ("Additional details."
            "Total_Sum_Insured should be the sum of all sum insured values in the pdf."
            "If the Issued_Date is not present, it should take the value from Risk_Start_Date."
            "Extract the PAN number from the section that includes the keyword 'PAN' under the TAX INVOICE heading."),
        
    "GO DIGIT LIFE INSURANCE LIMITED":(),
    "AEGON LIFE INSURANCE COMPANY LIMITED":(),
    "LIFE INSURANCE CORPORATION OF INDIA COMPANY LIMITED":(),
    "HDFC LIFE INSURANCE COMPANY LIMITED":(),
    "MAX LIFE INSURANCE COMPANY LIMITED":(),
    "ICICI PRUDENTIAL LIFE INSURANCE COMPANY LIMITED":(),
    "KOTAK MAHINDRA LIFE INSURANCE COMPANY LIMITED":(),
    "ADITYA BIRLA SUN LIFE INSURANCE COMPANY LIMITED":(),
    "TATA AIA LIFE INSURANCE COMPANY LIMITED":(),
    "SBI LIFE INSURANCE COMPANY LIMITED":(),
    "PNB METLIFE INDIA INSURANCE COMPANY LIMITED":(),
    "RELIANCE NIPPON LIFE INSURANCE COMPANY LIMITED":(),
    "AVIVA LIFE INSURANCE COMPANY INDIA COMPANY LIMITED":(),
    "SAHARA INDIA LIFE INSURANCE COMPANY LIMITED":(),
    "SHRIRAM LIFE INSURANCE COMPANY LIMITED":(),
    "BHARTI AXA LIFE INSURANCE COMPANY LIMITED":(),
    "IDBI FEDERAL LIFE INSURANCE COMPANY LIMITED":(),
    "CANARA HSBC ORIENTAL BANK OF COMMERCE LIFE INSURANCE COMPANY LIMITED":(),
    "PRAMERICA LIFE INSURANCE COMPANY LIMITED":(),
    "STAR UNION DAIICHI LIFE INSURANCE COMPANY LIMITED":(),
    "INDIAFIRST LIFE INSURANCE COMPANY LIMITED":(),
    "EDELWEISS TOKIO LIFE INSURANCE COMPANY LIMITED":(),
    "AGEAS FEDERAL LIFE INSURANCE COMPANY LIMITED":(),
    "BAJAJ ALLIANZ LIFE INSURANCE COMPANY LIMITED":(),
    "BANDHAN LIFE INSURANCE COMPANY LIMITED":(),

    }

def find_insurance_company(insurance_company_name):
    if not insurance_company_name:
        return None

    input_words = insurance_company_name.lower().split()
    if len(input_words) < 2:
        return None

    input_prefix = ' '.join(input_words[:2])
    
    for company in COMPANY_LIST:  # COMPANY_LIST already in your code
        company_words = company.lower().split()
        company_prefix = ' '.join(company_words[:2])
        
        if input_prefix == company_prefix:
            return company

    input_first_word = input_words[0]
    for company in COMPANY_LIST:
        company_first_word = company.lower().split()[0]
        if input_first_word == company_first_word:
            return company

    return None

# Fetch product list from external API
import requests

url = "https://demo.tecdata.in/api/general-products"

payload = {}
headers = {}

response1 = requests.request("GET", url, headers=headers, data=payload)

# print(response1.text)
# DEFAULT_INSTRUCTION = (
#     "First determine if this is a corporate or individual policy. "
#     "Then extract the following fields from the document and return only a valid JSON object with these keys, no extra text or markdown: "
#     "For corporate policies use these keys: " + ", ".join(CORPORATE_KEY_ORDER) + ". "
#     "For individual policies use these keys: " + ", ".join(INDIVIDUAL_KEY_ORDER) + ". "
#     "For Product_Name the value should be any one from PRODUCT_LIST: " + ", ".join(response1.json()) + ". "
#     "If a value is missing, use null as appropriate."
#     "Identify the insurer's name. Standardize it by (1) converting to uppercase, (2) replacing LTD/CO with LIMITED/Company, and (3) ensuring it ends with LIMITED."
#     "Reformat all date fields from the pdf to (DD-MM-YYYY) format."
#     "For Bussiness_Category field use : 'Fire', 'Travel', 'GMC & GPA', 'Liability', 'Marine', 'Miscellaneous', 'Hospital Cash' (HINT : Identify using Product_Name)."
#     "Insurance_Company_Branch use the single city name from the address field."
#     "For Proposer_Gender use:  'Male' or 'Female' or 'Others' based on the Proposer_Name field."
#     "For Policy_Term/Tenure_Type, it should be 'Monthly' or 'Yearly' based on the value in Policy_Term/Tenure without any numeric values in it. If the Policy_Term/Tenure is 2 months means the Policy_Term/Tenure_Type should be Monthly."
#     "For Policy_Term/Tenure, calculate the duration based on the Risk_Start_Date and Risk_End_Date, (Yearly = (e.g., 1 Year, 2 Years ), (Monthly = (e.g., 1 month, 2 months))."
#     "Also for the Policy_Term/Tenure field consider 12 months = 1 year."
#     "For Frequency field use: 'Monthly', 'Quarterly', 'Half-Yearly', 'Yearly', 'Single Premium Payment' as appropriate, it should not be null."
#     "For Policy_Status field, use the following categories: 'Issued', 'Query', 'Cancelled/Rejected', 'Under Process', 'Reversal' as appropriate."
#     "For Issued_Date, the date should not be a future date."
#     "For any missing, inapplicable, or invalid data (e.g., a masked phone number), the corresponding JSON value MUST be null."
#     "For Email, what is the customer email id ? (eg. corporate = contact@abcindustries.com and individual = john.doe@example.com otherwise null)."
#     "For Email, if it had masked value then set the value as 'null' (Email: jXXXXXXi@gmail.com → Output: null)."
#     "For Mobile & Mobile_Number field, if value the number contains masked or placeholder patterns (like any 'XXXX', 'XXXXX', 'XXXXXX', or similar), then set the value as 'null'."
#     "For Re_Enter_Policy_No, it should be same as Policy_No."
#     "For GST_Percentage: should be (18 %) for all pdf." 
#     "For Company_GST_Number, keyword should be (example: Customer GST/UIN No.: or GSTIN Number.)"
#     "For PAN, if it is not available, extract it from the Company_GST_Number by taking characters 2 to 12 of the GSTIN or Customer GST/UIN No. (e.g., 09ABCDE9876L1R4 → ABCDE9876L)."
#     "For Total_Sum_Insured keyword : Declared wages"
# )

DEFAULT_INSTRUCTION = f"""
You are an expert insurance policy data extractor.
Your task: STRICTLY output ONLY a valid JSON object — no text, no explanations, no markdown.

Step 1: Determine Client Type
- If corporate → return ONLY these keys in this exact order: {", ".join(CORPORATE_KEY_ORDER)}
- If individual → return ONLY these keys in this exact order: {", ".join(INDIVIDUAL_KEY_ORDER)}
- Do not add, remove, rename, or rearrange any keys.

Step 2: Apply these rules EXACTLY
1. If a value is missing, invalid, masked, or placeholder → null
2. Insurer name: UPPERCASE, replace LTD → LIMITED, CO → Company, MUST end with LIMITED
3. Dates: DD-MM-YYYY format only
4. Product_Name: MUST be exactly one from this list → {", ".join(response1.json())}
   Product_Name: 
   - Identify the insurance product name from the document ***heading, policy schedule, or certificate title.*** 
   - Search for keywords or phrases that match the predefined product list.  
   - Match the closest standardized product name from the list: {", ".join(response1.json())}.
   - Normalize variations in wording (e.g., "Burglary Policy Schedule" → "BURGLARY INSURANCE (SINGLE LOCATION AND MULTIPLE LOCATION)").  
   - If no match is found, set `"Product_Name" = null` to avoid misclassification.

   - If the document contains "Group Margabandhu Policy", set Product_Name = "GROUP PERSONAL ACCIDENT INSURANCE"
   - If Product_Name contains "Burglary Policy Schedule", set Product_Name = "BURGLARY INSURANCE (SINGLE LOCATION AND MULTIPLE LOCATION)".
5. Business_Category: One of → fire, travel, gmc_gpa, liability, marine, miscellaneous, hospital_cash (derive from Product_Name)
6. identify and extract only the correct branch district name from the following list: 
`   ***display the 1st letter only in uppercase and the rest in lowercase***
    Ariyalur, Chengalpattu, Chennai, Coimbatore, Cuddalore, Dharmapuri, Dindigul, Erode, Kallakurichi, Kancheepuram, Karur, Krishnagiri, Madurai, Mayiladuthurai, Nagapattinam, Kanniyakumari, Namakkal, Perambalur, Pudukottai, Ramanathapuram, Ranipet, Salem, Sivagangai, Tenkasi, Thanjavur, Theni, Thiruvallur, Thiruvarur, Thoothukudi, Trichirappalli, Thirunelveli, Tirupathur, Tiruppur, Tiruvannamalai,
    The Nilgiris, Vellore, Viluppuram, Virudhunagar, Bagalkot, Bellary, Belgaum, Bangalore, Bidar, Chamarajanagar, Chikballapur, Chikmagalur, Chitradurga, Dakshina Kannada, Davangere, Dharwad, Gadag, Hassan, Haveri, Gulbarga, Kodagu, Kolar, Koppal, Mandya, Mysore, Raichur, Ramanagara, Shimoga, Tumkur, Udupi, Uttara Kannada (Karwar), Vijayapura (Bijapur), Yadgir, Srikakulam, Vizianagaram, Parvathipuram, 
    Paderu, Visakhapatnam, Anakapalli, Kakinada, Amalapuram, Rajamahendravaram, Bheemavaram, Eluru, Machilipatnam, Vijayawada, Guntur, Bapatla, Narsaraopeta, Ongole, Nellore, Kurnool, Nandyal, Ananthapuram, Puttaparthy, Kadapa, Rayachoty, Chittoor, Tirupati, Adilabad, Bhadradri Kothagudem, Hanumakonda, Hyderabad, Jagtial, Jangoan, Jayashankar Bhoopalpally, Jogulamba Gadwal, Kamareddy, Karimnagar, Khammam,
    Komaram Bheem Asifabad, Mahabubabad, Mahabubnagar, Mancherial, Medak, Medchal-Malkajgiri, Mulug, Nagarkurnool, Nalgonda, Narayanpet, Nirmal, Nizamabad, Peddapalli, Rajanna Sircilla, Rangareddy, Sangareddy, Siddipet, Suryapet, Vikarabad, Wanaparthy, Warangal, Yadadri Bhuvanagiri, Alappuzha, Ernakulam, Idukki, Kannur, Kasaragod, Kollam, Kottayam, Kozhikode, Malappuram, Palakkad, Pathanamthitta, Thiruvananthapuram, 
    Thrissur, Wayanad, Andhra Pradesh, Arunachal Pradesh, Assam, Bihar, Chhattisgarh, Goa, Gujarat, Haryana, Himachal Pradesh, Jharkhand, Karnataka, Kerala, Madhya Pradesh, Maharashtra, Manipur, Meghalaya, Mizoram, Nagaland, Odisha, Punjab, Rajasthan, Sikkim, Tamil Nadu, Telangana, Tripura, Uttarakhand, Uttar Pradesh, West Bengal, Mumbai, Jayanagar, Kolkata, Payyanur.
    If no match is found in insurance_branch_id, use the value from branch_district.
    Output only the single clean district name without extra address text or punctuation
    - Should be the district extracted from Insurance_Company_Address.  
    - Must match exactly from the predefined district list.  
7. Proposer_Name split into: based on spaces, hyphens, and underscores.
   - Proposer_First_Name -
   - Proposer_Middle_Name -
   - Proposer_Last_Name -
8. Proposer_Gender: male / female / others (based on Proposer_Name)
9. Policy_Term_Tenure: Calculate from Risk_Start_Date and Risk_End_Date (calculate : 12 months = 1 year).
    ***Enter Policy_Term_Tenure in years or months as a number only, e.g., 1, 2, 3, 4, 5 ***
10.  Policy_Term_Tenure_Type: "monthly" or "yearly" (remove numeric values) — must be derived ONLY from the calculated Policy_Term_Tenure.
11. Frequency: Enter M for Monthly, Q for Quarterly, H for Half-Yearly, A for Yearly/Annual if the value is Single Premium it denoted as A.
12. Frequency MUST be null if Policy_Term_Tenure_Type = monthly
13. Issued_Date: Must NOT be a future date
14. Email:
    ***The Email-id should fetch only from customer details***.
    ***It should not fetch insurance company email id from the document***.
    ***If masked/obfuscated (e.g., jXXXXXXi@gmail.com) → set as null.***
    If corporate domain → extract (e.g., contact@abcindustries.com).
    If personal/individual → extract (e.g., john.doe@example.com).
    
15. If Mobile field contains a valid value → display it.
    The Expected Value is '9876543210' but the Actual Result is 'Null'.  
    Correct the Actual Result so that it matches the valid mobile number extracted from the document.  
    Final Corrected Value: 9876543210  
    If Mobile or Mobile_Number contains "X" → set Mobile = null and Mobile_Number = null.

16. Re_Enter_Policy_No: MUST match Policy_No exactly
17. GST_Percentage: Always "18 %"
18. Company_GST_Number: 
       - value from ***Customer GST/UIN No.***
       - value from ***GSTIN Number***
       - value from ***GSTIN***
19. Extract "PAN" with these rules:
    ***Company_GST_Number is available → take characters [2:12] → PAN.***
    ***Otherwise set "PAN" = null.***
20. Total_Sum_Insured classification:
    Extract the numeric value immediately following these keywords (case-insensitive):
    ***Declared wages***
    ***Total Sum Insured***
    ***Sum Insured***
    ***Total Wages***
    Return the value in numeric form (without commas, currency symbols, or words like “Rs.”).

Step 3: Output Requirements
- JSON must be syntactically valid
- Keys EXACTLY as listed (case-sensitive) and in the same order as the list
- No extra keys allowed
- No comments, markdown, or text outside JSON
"""

COMPANY_LIST = list(COMPANY_INSTRUCTIONS.keys())

# Standardize and clean extracted policy data
def standardize_policy_data(data):
    """
    Cleans up dictionary values by removing parentheses text, calculation results, and standardizing NA/irrelevant values.
    Handles non-string values and extra whitespace/commas in numbers.
    """
    import re
    keywords = [
        'eligible', 'not applicable', 'not provided', 'not explicitly', 'not specified',
        'not available', 'unclear', 'not opted', 'not mentioned', 'na', 'nan'
    ]
    cleaned = {}
    for key, value in data.items():
        if value is None:
            cleaned[key] = None
            continue
        val_str = str(value).strip()
        val_str = re.sub(r'\s*\([^)]*\)', '', val_str)
        calc_match = re.search(r'([\d,]+\.\d{2})\s*$', val_str)
        if '=' in val_str and calc_match:
            val_str = calc_match.group(1)
        if any(re.search(rf'\b{k}\b', val_str, re.IGNORECASE) for k in keywords):
            cleaned[key] = None
            continue
        val_str = re.sub(r'\d+(\.\d{2})?\s*[+\-]\s*\d+(\.\d{2})?\s*=\s*', '', val_str)
        if re.fullmatch(r'[\d,]+(\.\d{2})?', val_str):
            val_str = val_str.replace(',', '').strip()
        cleaned[key] = val_str if val_str else None

    gstin = cleaned.get("Company_GST_Number")
    if gstin and (not cleaned.get("PAN") or cleaned.get("PAN") == "null"):
        if len(gstin) >= 12:
            pan_candidate = gstin[2:12]
            if re.match(r'^[A-Z]{5}[0-9]{4}[A-Z]$', pan_candidate):
                cleaned["PAN"] = pan_candidate
            else:
                cleaned["PAN"] = None
        else:
            cleaned["PAN"] = None

    return cleaned

# Detect whether the policy is corporate or individual from raw PDF text
def detect_client_type(pdf_text):
    corporate_keywords = [
        "private limited", "pvt ltd", "ltd.", "ltd", "llp", "corporation", 
        "inc", "company", "co.", "limited"
    ]
    individual_keywords = [
        "son of", "daughter of", "s/o", "d/o", "husband", "wife", 
        "dob", "date of birth", "gender"
    ]

    text_lower = pdf_text.lower()

    if any(word in text_lower for word in corporate_keywords):
        return "corporate"
    elif any(word in text_lower for word in individual_keywords):
        return "individual"
    return None


# Normalize Product_Name to match PRODUCT_LIST
from difflib import get_close_matches

def normalize_product_name(extracted_name, valid_list):
    if not extracted_name:
        return None
    matches = get_close_matches(extracted_name.strip().lower(),
                                 [p.lower() for p in valid_list],
                                 n=1, cutoff=0.6)
    if matches:
        for p in valid_list:
            if p.lower() == matches[0]:
                return p
    return extracted_name 


def generate_policy_output(data: dict) -> JsonResponse:
    try:
        # print(data)
        # data = json.loads(request.body.decode())
        # model = data.get('model', 'gemini-2.5-pro')
        pdf_filenames = data.get('file')
        url1 = data.get("url")

        person_code = data.get("person_code")
        if not pdf_filenames:
            return JsonResponse({"error": "No PDF file(s) provided."}, status=400)

        # api_key = get_api_key()
        # genai.configure(api_key=api_key)
        # model_name = model if model in MODELS else MODELS[0]
        # model_obj = genai.GenerativeModel(model_name=model_name, generation_config=MODEL_CONFIG)
        model1="models/gemini-2.5-flash-lite-preview-06-17"
        model = genai.GenerativeModel(model1, generation_config=MODEL_CONFIG)
        # print("model:", model)
        results = []
        for filename in pdf_filenames.split(","):
            filename = filename.strip()
            if not filename:
                continue

            try:
                # if url1 in ["live", "demo"]:
                if url1 == "live":
                    base_url = "https://erpproject.blr1.digitaloceanspaces.com/live/general_datasheet/"
                else:
                    base_url = "https://erpproject.blr1.digitaloceanspaces.com/uat/general_datasheet/"

                file_url = f"{base_url}{filename}"
                # print("Fetching PDF from URL:", file_url)
                response = requests.get(file_url)
                if response.status_code == 200:
                    pdf_bytes = response.content
                    pdf_text = extract_text_from_pdf(pdf_bytes)
                    client_type = detect_client_type(pdf_text)
                else:
                    results.append({
                        "error": f"Failed to fetch PDF from {file_url}. Status code: {response.status_code}",
                        "filename": filename
                    })
                    continue

                # else:
                #     # pdf_path = os.path.join(PDF_BASE_URL, pdf_filename)
                #     pdf_bytes = base_url + filename
                #     pdf_text = extract_text_from_pdf(pdf_bytes)

                pdf_text_lower = pdf_text.lower()

                matched_company = None
                for company in COMPANY_LIST:
                    if company.lower() in pdf_text_lower:
                        matched_company = company
                        break

                system_instruction = COMPANY_INSTRUCTIONS.get(matched_company, "")
                prompt = f"{DEFAULT_INSTRUCTION}\n{system_instruction}\n{pdf_text}"
                print(f"Processing {filename} - matched company: {matched_company or 'None'}")

                messages = [{"role": "user", "parts": [prompt]}]
                response = model.generate_content(messages)
                # print(response)
                try:
                    cleaned = clean_gemini_response(response.text)
                    output_json = json.loads(cleaned)
                    output_json = standardize_policy_data(output_json)
                    output_json["Uploaded_Date"] = datetime.today().strftime("%d-%m-%Y")
 
                    output_json["Product_Name"] = normalize_product_name(
                    output_json.get("Product_Name"),
                    PRODUCT_LIST
                    )

                    insurer_name_raw = output_json.get("Insurance_Company_Name", "")
                    matched_insurer = find_insurance_company(insurer_name_raw)
                    output_json["Insurance_Company_Name"] = matched_insurer if matched_insurer else None

                    client_type = (output_json.get("Type_of_Client") or "").strip().lower()
                    output_json["Type_of_Client"] = client_type if client_type in ["corporate", "individual"] else None
                    expected_keys = CORPORATE_KEY_ORDER if client_type == "corporate" else INDIVIDUAL_KEY_ORDER if client_type == "individual" else []

                    for key in expected_keys:
                        if key not in output_json:
                            output_json[key] = None

                except Exception as e:
                    output_json = {
                        "error": f"Failed to parse JSON for file {filename}: {str(e)}",
                        "raw_output": response.text,
                        "filename": filename
                    }

                output_json["filename"] = filename  # Add filename for traceability
                output_json["person_code"] = person_code
                results.append(output_json)

                # Use pdf_text as 'text' for the check
                text = pdf_text
                json_payload = json.dumps(output_json)
                # print(results)
                if url1 == "live":
                    post_url = 'https://erp.tecdata.in/api/general_ocr_add'
                    headers = {'Content-Type': 'application/json'} 
                else: #demo
                    post_url = 'https://demo.tecdata.in/api/general_ocr_add'
                    headers = {'Content-Type': 'application/json'}

                if not text or text == "No text could be extracted from the PDF":
                    message = "Unable to read the PDF document."
                    output_json["message"] = message
                    output_json["status"] = False   
                else:
                    post_response = requests.post(post_url, data=json_payload, headers=headers)
                    print("Post response status code:", post_response.text)
                    try:
                        api_result = post_response.json()
                        output_json["status"] = api_result.get("status", False)
                        output_json["message"] = api_result.get("message", "No message")
                        return JsonResponse(output_json)
                        # return JsonResponse(post_response.json(), safe=False)
                    except:
                        output_json["message"] = "Invalid JSON response from API"
                        output_json["status"] = post_response.status_code == 200
                        output_json["error"] = post_response.text 
                # results.append(output_json)
            except Exception as e:
                results.append({ 
                    "error": f"Failed to process file {filename}: {str(e)}",
                    "trace": traceback.format_exc(),
                    "filename": filename
                })

        print("Response JSON:", results) 
        if len(results) == 1:
            return JsonResponse(results[0], safe=False) 
        return JsonResponse(results, safe=False)  # List of responses

    except Exception as e:
        return HttpResponseServerError(json.dumps({
            "error": str(e),
            "trace": traceback.format_exc()
        }), content_type="application/json")