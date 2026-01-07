import fitz  # PyMuPDF
import pytesseract
import pdfplumber
import PyPDF2
from io import BytesIO
from PIL import Image
import io
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
from django.core.files.uploadedfile import InMemoryUploadedFile
import google.generativeai as genai
import json
import re
from dotenv import load_dotenv
import os
import requests
import random
from datetime import datetime

load_dotenv()  # Only needed if using .env files during local dev

# Load API keys and model configs
API_KEYS = os.getenv("GOOGLE_API_KEYS", "").split(",")
MODELS = [
    "models/gemini-2.5-pro",
    "models/gemini-2.5-flash",
    "models/gemini-2.5-flash-lite-preview-06-17"
]

MODEL_CONFIG = {
    "temperature": 0.0,        # No randomness
    "top_p": 1.0,              # Consider all tokens
    "top_k": 40,               # Sampling from top-k tokens
    "max_output_tokens": 50000 # Large output size
}

# ======== Pick random API Key & Model ========= #
current_api_key = random.choice(API_KEYS)
genai.configure(api_key=current_api_key)
model = genai.GenerativeModel(random.choice(MODELS), generation_config=MODEL_CONFIG)

def gemini_output(prompt, system_prompt, model_name=None, retries=5, initial_delay=5):
    global total_tokens_used
    """Generates AI response using Gemini models with system prompt support and fallback on rate limits."""

    selected_model = model_name if model_name else "models/gemini-2.5-flash"
    print(f"🚀 Using model: {selected_model}")

    delay = initial_delay
    attempt = 0

    while attempt < retries:
        try:
            current_api_key = random.choice(API_KEYS)
            print(f"Using API key: {current_api_key[:4]}*** and model: {selected_model}")

            # Configure API key
            genai.configure(api_key=current_api_key)

            # Create model instance
            model = genai.GenerativeModel(
                model_name=selected_model,
                generation_config=MODEL_CONFIG,
                system_instruction=system_prompt  # ✅ system prompt added here
            )

            # Generate response
            response = model.generate_content(prompt)

            # Token usage logs
            if hasattr(response, "token_usage"):
                total_tokens_used += response.token_usage.total_tokens
                print(f"📊 Tokens used this request: {response.token_usage.total_tokens}")
                print(f"📈 Total tokens used: {total_tokens_used}")
            elif hasattr(response, "usage"):
                total_tokens_used += response.usage.total_tokens
                print(f"📊 Tokens used this request: {response.usage.total_tokens}")
                print(f"📈 Total tokens used: {total_tokens_used}")

            if hasattr(response, "text"):
                return response.text
            elif hasattr(response, "parts") and response.parts:
                return response.parts[0].text
            else:
                print("⚠️ Empty or malformed response:", response)
                return "🚨 Request failed: No text content returned by the model."

        except Exception as e:
            error_msg = str(e)
            print(f"❌ Attempt {attempt + 1} failed: {error_msg}")

            if "429" in error_msg or "quota" in error_msg.lower():
                remaining_models = [m for m in MODELS if m != selected_model]
                if remaining_models:
                    selected_model = random.choice(remaining_models)
            else:
                print("🛑 Non-rate-limit error occurred. Aborting.")
                return f"🚨 Request failed: {error_msg}"

        attempt += 1

    return "🚨 All attempts failed due to repeated rate limits or errors."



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


from datetime import datetime

def convert_date_format(value):
    date_formats = [
        "%d-%m-%Y", "%d-%b-%Y", "%d-%B-%Y",   # 19-04-2025, 19-Apr-2025, 19-April-2025
        "%d-%m-%y", "%d-%b-%y", "%d-%B-%y",   # 19-04-25, 19-Apr-25, 19-April-25
        "%d/%m/%Y", "%d/%b/%Y", "%d/%B/%Y",   # with slashes
        "%d/%m/%y", "%d/%b/%y", "%d/%B/%y"    # short year with slashes
    ]
    
    for fmt in date_formats:
        try:
            parsed_date = datetime.strptime(value.strip(), fmt)
            return parsed_date.strftime("%d-%m-%Y")  # hyphen output
        except ValueError:
            continue
    return value


# --- Recursive function to update JSON ---
def process_json(obj, parent_key=None):
    special_uppercase_fields = {"proposer_ped_status", "pan_available"}

    if isinstance(obj, dict):
        return {k: process_json(v, k) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [process_json(item, parent_key) for item in obj]
    elif isinstance(obj, str):
        lower_val = obj.lower()
        if lower_val == "yes":
            return "YES" if parent_key in special_uppercase_fields else "Yes"
        elif lower_val == "no":
            return "NO" if parent_key in special_uppercase_fields else "No"
        else:
            return convert_date_format(obj)
    else:
        return obj

    
def validate_or_fill_gst(data: dict) -> dict:
    """
    First trust Gemini's gst_value.
    Then validate: if missing or incorrect, calculate as:
    gst_value = premium_w_tax - Premium_Without_Tax
    """
    try:
        premium_with_tax = float(data.get("premium_w_tax", 0) or 0)
        premium_without_tax = float(data.get("Premium_Without_Tax", 0) or 0)

        # Gemini's gst_value
        gst_value_raw = data.get("gst_value")
        try:
            gst_value = float(gst_value_raw) if gst_value_raw not in [None, "", " "] else None
        except ValueError:
            gst_value = None

        expected_gst = round(premium_with_tax - premium_without_tax, 2)

        # Case 1: gst missing → calculate
        if gst_value is None:
            data["gst_value"] = f"{expected_gst:.2f}"

        # Case 2: gst incorrect → overwrite
        elif abs(gst_value - expected_gst) > 0.01:  # tolerance for rounding
            data["gst_value"] = f"{expected_gst:.2f}"

    except Exception:
        data["gst_value"] = "0.00"  # fallback if anything fails

    return data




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


def extracted_pdf(pdf_content):
    """
    Tries to extract text using PyMuPDF, pdfplumber, and PyPDF2.
    Falls back to Gemini OCR if normal extraction fails.
    """
    combined_text = ""

    if isinstance(pdf_content, str):  # file path
        with open(pdf_content, 'rb') as f:
            pdf_content = f.read()

    pdf_stream = BytesIO(pdf_content)

    # Try pdfplumber
    try:
        text_pdfplumber = ""
        with pdfplumber.open(pdf_stream) as pdf:
            for page in pdf.pages:
                text_pdfplumber += page.extract_text() or ""
        combined_text += text_pdfplumber
    except Exception as e:
        print(f"pdfplumber failed: {e}")

    # Try PyPDF2
    try:
        pdf_stream.seek(0)
        reader = PyPDF2.PdfReader(pdf_stream)
        text_pypdf2 = ""
        for page in reader.pages:
            text_pypdf2 += page.extract_text() or ""
        combined_text += text_pypdf2
    except Exception as e:
        print(f"PyPDF2 failed: {e}")

    # Try PyMuPDF
    try:
        pdf_stream.seek(0)
        doc = fitz.open(stream=pdf_stream, filetype="pdf")
        text_pymupdf = ""
        for page in doc:
            text_pymupdf += page.get_text() or ""
        combined_text += text_pymupdf
    except Exception as e:
        print(f"PyMuPDF failed: {e}")

    # If still no text, fallback to Gemini OCR
    if not combined_text.strip():
        print("No text extracted from PDF parsers, using Gemini OCR...")
        combined_text = extract_text_using_gemini(pdf_content)

    # Clean up text
    combined_text = combined_text.replace('\n', ' ').replace('\r', ' ').strip()

    return combined_text


# List of allowed insurance companies
insurance_companies = [
    "ADITYA BIRLA HEALTH INSURANCE COMPANY LIMITED",
    "TATA AIG GENERAL INSURANCE COMPANY LIMITED",
    "CARE HEALTH INSURANCE COMPANY LIMITED",
    "GO DIGIT GENERAL INSURANCE COMPANY LIMITED",
    "HDFC ERGO GENERAL INSURANCE COMPANY LIMITED",
    "BAJAJ ALLIANZ GENERAL INSURANCE COMPANY LIMITED",
    "NIVA BUPA HEALTH INSURANCE COMPANY LIMITED",
    "STAR HEALTH ALLIED INSURANCE COMPANY LIMITED",
    "RELIANCE NIPPON LIFE INSURANCE COMPANY LIMITED",
    "CHOLAMANDALAM MS GENERAL INSURANCE COMPANY LIMITED",
    "FUTURE GENERALI INDIA INSURANCE COMPANY LIMITED",
    "EDELWEISS GENERAL INSURANCE ZUNO COMPANY LIMITED",
    "ICICI LOMBARD GENERAL INSURANCE COMPANY LIMITED",
    "DHFL GENERAL INSURANCE COMPANY LIMITED",
    "MANIPAL CIGNA HEALTH INSURANCE COMPANY LIMITED",
    "HDFC ERGO APOLLO MUNICH HEALTH INSURANCE COMPANY LIMITED",
    "GALAXY HEALTH INSURANCE COMPANY LIMITED",
    "CIGNA TTK HEALTH INSURANCE COMPANY LIMITED",
    "L&T GENERAL INSURANCE COMPANY LIMITED",
    "NATIONAL INSURANCE COMPANY LIMITED",
    "RAHEJA QBE GENERAL INSURANCE COMPANY LIMITED",
    "RELIANCE GENERAL INSURANCE COMPANY LIMITED",
    "SBI GENERAL INSURANCE COMPANY LIMITED",
    "SHRIRAM GENERAL INSURANCE COMPANY LIMITED",
    "THE NEW INDIA ASSURANCE COMPANY LIMITED",
    "THE ORIENTAL INSURANCE COMPANY LIMITED",
    "UNITED INDIA INSURANCE COMPANY LIMITED",
    "UNIVERSAL SOMPO GENERAL INSURANCE COMPANY LIMITED",
    "ACKO GENERAL INSURANCE COMPANY LIMITED",
    "BHARTI AXA GENERAL INSURANCE COMPANY LIMITED",
    "RELIANCE NIPPON LIFE INSURANCE COMPANY LIMITED",
    "LIBERTY GENERAL INSURANCE COMPANY LIMITED",
    "IFFCO TOKIO GENERAL INSURANCE COMPANY LIMITED",
    "KOTAK MAHINDRA GENERAL INSURANCE COMPANY LIMITED",
    "LIBERTY VIDEOCON GENERAL INSURANCE COMPANY LIMITED",
    "MAGMA HDI GENERAL INSURANCE COMPANY LIMITED",
    "ROYAL SUNDARAM GENERAL INSURANCE COMPANY LIMITED"
]


def find_insurance_company(text):
    """
    Finds and returns a valid insurance company from the text.
    Checks the first word first, then falls back to second word match.
    """
    input_words = text.lower().split()
    if len(input_words) < 2:
        return None

    input_first_word = input_words[0]
    input_second_word = input_words[1]

    # 1️⃣ First check: match first word
    for company in insurance_companies:
        company_first_word = company.lower().split()[0]
        if input_first_word == company_first_word:
            print(f"✅ Found valid insurance company (first word match): {company}")
            return company

    # 2️⃣ Second check: match second word
    for company in insurance_companies:
        company_words = company.lower().split()
        if len(company_words) >= 2 and input_second_word == company_words[1]:
            print(f"✅ Found valid insurance company (second word match): {company}")
            return company

    print("❌ No valid insurance company found in text.")
    return None




def consolidate_to_array_json(data):
    """
    Consolidates insured details into a single structure with an array of insured members.
    Preserves real values if present.
    """
    if not data or not isinstance(data, list):
        return {}

    # Base record without insured-specific fields
    base_record = data[0].copy()
    insured_fields = [
        'Insured_Name', 'Insured_DOB', 'Relationship',
        'Insured_Gender', 'Insured_PED', 'PED_Remarks'
    ]
    for field in insured_fields:
        base_record.pop(field, None)

    # Build insured array from actual values
    insured_array = []
    for record in data:
        insured_info = {
            "InsurerName": record.get('InsurerName'),
            "InsurerDob": record.get('InsurerDob'),
            "Insured_Age": record.get('Insured_Age'),
            "InsuredRelationship": record.get('InsurerRelationship'),
            "InsurerGender": record.get('InsuredGender'),
            "InsurerPedStatus": record.get('InsuredPedStatus'),
            "InsuredPed": record.get('InsurerPed'),
        }
        insured_array.append(insured_info)

    base_record['Insured'] = insured_array
    return base_record



def process_json_data(json_data):
    """
    Processes JSON data: loads it, validates company, and consolidates insured details.
    """
    if isinstance(json_data, str):
        data = json.loads(json_data)
    else:
        data = json_data

    if not data:
        return {}

    text = json.dumps(data)  # Combine all data text for company validation
    valid_company = find_insurance_company(text)
    print(valid_company)

    if not valid_company:
        raise ValueError("Invalid insurance company in document")

    consolidated_data = consolidate_to_array_json(data)
    consolidated_data['Insurance_Company'] = valid_company
    return consolidated_data


def extract_text_from_pdf(data):
   

    combined_text = ""

    try:
        url1=data["url"]
        pdf_file_name = data['file']
        # print(url1)
        # PDF filename from client
        # pdf_file_name = pdf_file_name.split(",")
        if url1 in ["live", "demo"] and pdf_file_name:
            if url1 == "live":
                base_url = "https://erpproject.blr1.digitaloceanspaces.com/live/health_salessheet/"
            elif url1 == "demo":
                base_url = "https://erpproject.blr1.digitaloceanspaces.com/uat/health_salessheet/"
            
            url = f"{base_url}{pdf_file_name}"
            print("Fetching PDF from URL:", url)

            response = requests.get(url)
            if response.status_code == 200:
                pdf_bytes = response.content
                file_name = pdf_file_name
                output_data=extracted_pdf(pdf_bytes)
            else:
                return JsonResponse({'error': f"Failed to fetch PDF from {url}. Status code: {response.status_code}"}, status=400)
        
        # # Process the PDF (from URL or upload)
        # try:
        #     doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        # except Exception as e:
        #     return JsonResponse({'error': f"Error opening {file_name}: {str(e)}"}, status=400)

        # for page_num in range(len(doc)):
        #     page = doc.load_page(page_num)
        #     text = page.get_text()

        #     if not text.strip():
        #         # OCR fallback
        #         pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        #         img_data = pix.tobytes("png")
        #         image = Image.open(io.BytesIO(img_data))
        #         ocr_text = pytesseract.image_to_string(
        #             image,
        #             lang='eng',
        #             config='--psm 6 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz .,!?;:-'
        #         )
        #         text = ocr_text if ocr_text.strip() else f"[No text detected on page {page_num + 1}]"
        #         method = "OCR"
        #     else:
        #         method = "Direct"

        #     combined_text += f"\n============= Page {page_num + 1} ({method}) =============\n{text}"

        # doc.close()

          # Gemini AI Processing
        # current_api_key = random.choice(API_KEYS)
        # current_model = random.choice(MODELS)
        # current_model = "models/gemini-2.5-flash-lite-preview-06-17"

        # print(f"Using API key: {current_api_key[:4]}*** and model: {current_model}")

        # genai.configure(api_key=current_api_key)
        # print(output_data)
        prompt=f"""
                                          
        Read this content: {output_data}

    This document contains information for multiple users. For Insured name, extract and return the following health insurance policy details as separate valid JSON String. Each user’s data should be in a different JSON object within an array. Respond ONLY with raw JSON objects for each user, 
    no explanation, no markdown formatting, no code blocks, no raw json.
    
note : I have a JSON file where some numeric values are written as strings and include commas (,) and slashes (/_) at the end — for example: "7,147/_" or "1,090/_".
Please remove all commas and slashes from such values so that:

"7,147/_" becomes "7147"

"1,090/_" becomes "1090"

"6,057.00" becomes "6057.00"

Make sure only the numeric string values are cleaned. Do not modify keys or other text values.
-insurance_branch_id should be district

~Note: insurance_branch_id -> identify and extract only the correct branch district name from the following list:
Ariyalur, Chengalpattu, Chennai, Coimbatore, Cuddalore, Dharmapuri, Dindigul, Erode, Kallakurichi, Kancheepuram, Karur, Krishnagiri, Madurai, Mayiladuthurai, Nagapattinam, Kanniyakumari, Namakkal, Perambalur, Pudukottai, Ramanathapuram, Ranipet, Salem, Sivagangai, Tenkasi, Thanjavur, Theni, Thiruvallur, Thiruvarur, Thoothukudi, Trichirappalli, Thirunelveli, Tirupathur, Tiruppur, Tiruvannamalai, The Nilgiris, Vellore, Viluppuram, Virudhunagar, Bagalkot, Bellary, Belgaum, Bangalore, Bidar, Chamarajanagar, Chikballapur, Chikmagalur, Chitradurga, Dakshina Kannada, Davangere, Dharwad, Gadag, Hassan, Haveri, Gulbarga, Kodagu, Kolar, Koppal, Mandya, Mysore, Raichur, Ramanagara, Shimoga, Tumkur, Udupi, Uttara Kannada (Karwar), Vijayapura (Bijapur), Yadgir, Srikakulam, Vizianagaram, Parvathipuram, Paderu, Visakhapatnam, Anakapalli, Kakinada, Amalapuram, Rajamahendravaram, Bheemavaram, Eluru, Machilipatnam, Vijayawada, Guntur, Bapatla, Narsaraopeta, Ongole, Nellore, Kurnool, Nandyal, Ananthapuram, Puttaparthy, Kadapa, Rayachoty, Chittoor, Tirupati, Adilabad, Bhadradri Kothagudem, Hanumakonda, Hyderabad, Jagtial, Jangoan, Jayashankar Bhoopalpally, Jogulamba Gadwal, Kamareddy, Karimnagar, Khammam, Komaram Bheem Asifabad, Mahabubabad, Mahabubnagar, Mancherial, Medak, Medchal-Malkajgiri, Mulug, Nagarkurnool, Nalgonda, Narayanpet, Nirmal, Nizamabad, Peddapalli, Rajanna Sircilla, Rangareddy, Sangareddy, Siddipet, Suryapet, Vikarabad, Wanaparthy, Warangal, Yadadri Bhuvanagiri, Alappuzha, Ernakulam, Idukki, Kannur, Kasaragod, Kollam, Kottayam, Kozhikode, Malappuram, Palakkad, Pathanamthitta, Thiruvananthapuram, Thrissur, Wayanad, Andhra Pradesh, Arunachal Pradesh, Assam, Bihar, Chhattisgarh, Goa, Gujarat, Haryana, Himachal Pradesh, Jharkhand, Karnataka, Kerala, Madhya Pradesh, Maharashtra, Manipur, Meghalaya, Mizoram, Nagaland, Odisha, Punjab, Rajasthan, Sikkim, Tamil Nadu, Telangana, Tripura, Uttarakhand, Uttar Pradesh, West Bengal, Mumbai, Jayanagar, Kolkata, Payyanur.
If no match is found in insurance_branch_id, use the value from branch_district.
Output only the single clean district name without extra address text or punctuation

     {{
    "insurance_company_name": "[value]",
    "business_category": "Choose one of: Health, Accident Care",
    "insurance_branch_id": "[Extract the exact branch location of the insurance company from the document, select only the correct branch district name  (e.g., “Mumbai”, “Pune”) . Do not abbreviate.]",
    "plan_name": "Extract the exact plan name of the insurance policy from the document.The plan name is usually printed prominently on the first or second page of the policy schedule or certificate.Look for words like Plan Name, Product Name, Policy Type, or a bold heading describing the insurance product.Do not include subplan, category, or company name — return only the main plan name as written in the document.Example: Star Health Family Health Optima, TATA AIG MEDICARE PREMIER, ELEVATE FAMILY FLOATER.If no plan name is found, return an empty string",
    "subplan_name": "[What is the subplan name ?]",
    "addon_cover_status": "Set to 'Yes' only if the document contains a 'Room Modifier' section or value under optional add-on covers; otherwise, set to 'No'.,
    "addon_cover_remarks": "[If addon_cover_status is 'Yes', extract only the value or description corresponding to 'Room Modifier' exactly as it appears in the document; otherwise, return an empty string.]",
    "business_type": " If value is 'New Business', enter 'fresh'. If value is 'renewal', 'portability', or 'renewal code change', keep as is",
    "proposer_name": "[value]",
    "proposer_gender": "male / female / others",
    "proposer_dob": "[dd-mm-yyyy]",
    "proposer_ped_status": "Yes / NO",
    "proposer_ped": "[Enter PED details if proposer_ped_status is Yes, else leave null]",
    "pan_available": "YES / NO",
    "pan_no": "[Show only if pan_available is YES and PAN is not masked. If pan_available is NO or PAN is masked, do not include pan_no in the output.]",
    "proposer_email": [the value If email is available, enter full email ID. If it is masked, enter null .Example:Email: "jXXXXXXi@gmail.com" → Output: null],
    "proposer_mobile": "[if value the number contains masked or placeholder patterns (like any "XXXX", "XXXXX", "XXXXXX", or similar), then set the value as null.]",
    "permanent_address": "[value]",
    "communication_address": "[If available, show the communication address. If not available, copy the value from permanent_address]",
    "state": "[value]",
    "occupation": "[value]",
    "InsurerName": "[value show the separate value for the insured person one by one in next line]",
    "InsurerDob": "[dd-mm-yyyy]",
    "Insured_Age":"[value]",
    "InsurerRelationship": "[value]",
    "InsuredGender": "[Father,Son,Grandfather -> the value is male. Mother,Daughter,Grandmother ->the value is female]",
    "InsuredPedStatus": "Yes / No",
    "InsurerPed": "[value if PED is Yes]",
    "nominee_name": "[value]",
    "nominee_dob": "[dd-mm-yyyy]",
    "Nominee_Age": "[What is the nominee age ?]", 
    "nominee_relationship": "[What is the relationship of the nominee ? .Extract only the exact relationship of the nominee to the proposer (e.g., Father, Mother, Spouse, Son, Daughter, Brother, Sister, etc.). Remove any prefixes like 'Mr.', 'Mrs.', or additional descriptions.]", 
    "policy_term": "[Enter policy term in years as a number only, e.g., 1, 2, 3, 4, 5]",
    "premium_frequency": "[Enter M for Monthly, Q for Quarterly, H for Half-Yearly, A for Yearly/Annual if the value is Single Premium it denoted as A.]",
    "premium_w_tax": "[value]",
    "policy_gst": "what is the total gst percent?. Percentage with exactly one space before the % sign. The GST percentage may appear as a decimal value like 18.0 or 5.5; convert it to an integer percentage format with a one space % sign (e.g., 18 %, 5 %).",
    "gst_value": "[value]",
    "Premium_Without_Tax": "[value]",
    "total_sum_insured": "[value]",
    "policy_no": "[value]",
    "policy_from_date": "[value]",
    "policy_to_date": "[value]",
    "Vizza_code": "[value]",
    "Vizza_name": "[value]",
    }}
    
    """  # truncated prompt for brevity
        
        system_prompt = """
You are an expert insurance analyst.
Your role is to accurately extract and fill policyholder, nominee, premium, payment, and policy details from a provided insurance policy document. 
Your output must strictly follow a pre-defined JSON template named `Generated json`.

for amount do not give in decimal values

Important instructions:
- Return `None` (without quotes) for any field where the data is missing or not found in the document.
- Standardize names to UPPERCASE where applicable (e.g., Insurance Company Name).
- Correct “IFFCO TOKIO” to `"IFFCO-TOKIO"` always.
- Your final response must be only the completed JSON object — **no explanation, no extra text**.

1. Proposer Details:
- Email → always lowercase.  
- Mobile → always 10 digits (strip +91).    

2. Premium Details:
- Remove ₹ symbol and commas.  
-  for amount do not give in decimal values
  `Total_Premium_With_Tax|Collected_premium`,  
  `GST_AMOUNT`,  
  `Total_Premium_Without_Tax`,  
  `Annualised_Net_Premium`,  
  `Total_Sum_Assured`.  
    - All other numeric fields should be integers (no decimals). 

    Rules: **total_sum_insured**
    -Always capture the numeric value correctly, respecting Indian number formatting (e.g., 5,00,000 = five lakh).
    -Remove all commas from the value before returning.
    -for amount do not give in decimal values
    -Do not multiply or inflate the value (avoid 50000000 errors).
    -If multiple sum insured values are present (e.g., per insured member), capture each separately. 

3. Proposer State:
- Must be from the given valid state list in **Title Case**.

4. Insurance_Company_Branch_Name:
identify and extract only the correct branch district name from the following list:
Ariyalur, Chengalpattu, Chennai, Coimbatore, Cuddalore, Dharmapuri, Dindigul, Erode, Kallakurichi, Kancheepuram, Karur, Krishnagiri, Madurai, Mayiladuthurai, Nagapattinam, Kanniyakumari, Namakkal, Perambalur, Pudukottai, Ramanathapuram, Ranipet, Salem, Sivagangai, Tenkasi, Thanjavur, Theni, Thiruvallur, Thiruvarur, Thoothukudi, Trichirappalli, Thirunelveli, Tirupathur, Tiruppur, Tiruvannamalai,
The Nilgiris, Vellore, Viluppuram, Virudhunagar, Bagalkot, Bellary, Belgaum, Bangalore, Bidar, Chamarajanagar, Chikballapur, Chikmagalur, Chitradurga, Dakshina Kannada, Davangere, Dharwad, Gadag, Hassan, Haveri, Gulbarga, Kodagu, Kolar, Koppal, Mandya, Mysore, Raichur, Ramanagara, Shimoga, Tumkur, Udupi, Uttara Kannada (Karwar), Vijayapura (Bijapur), Yadgir, Srikakulam, Vizianagaram, Parvathipuram, 
Paderu, Visakhapatnam, Anakapalli, Kakinada, Amalapuram, Rajamahendravaram, Bheemavaram, Eluru, Machilipatnam, Vijayawada, Guntur, Bapatla, Narsaraopeta, Ongole, Nellore, Kurnool, Nandyal, Ananthapuram, Puttaparthy, Kadapa, Rayachoty, Chittoor, Tirupati, Adilabad, Bhadradri Kothagudem, Hanumakonda, Hyderabad, Jagtial, Jangoan, Jayashankar Bhoopalpally, Jogulamba Gadwal, Kamareddy, Karimnagar, Khammam,
Komaram Bheem Asifabad, Mahabubabad, Mahabubnagar, Mancherial, Medak, Medchal-Malkajgiri, Mulug, Nagarkurnool, Nalgonda, Narayanpet, Nirmal, Nizamabad, Peddapalli, Rajanna Sircilla, Rangareddy, Sangareddy, Siddipet, Suryapet, Vikarabad, Wanaparthy, Warangal, Yadadri Bhuvanagiri, Alappuzha, Ernakulam, Idukki, Kannur, Kasaragod, Kollam, Kottayam, Kozhikode, Malappuram, Palakkad, Pathanamthitta, Thiruvananthapuram, 
Thrissur, Wayanad, Andhra Pradesh, Arunachal Pradesh, Assam, Bihar, Chhattisgarh, Goa, Gujarat, Haryana, Himachal Pradesh, Jharkhand, Karnataka, Kerala, Madhya Pradesh, Maharashtra, Manipur, Meghalaya, Mizoram, Nagaland, Odisha, Punjab, Rajasthan, Sikkim, Tamil Nadu, Telangana, Tripura, Uttarakhand, Uttar Pradesh, West Bengal, Mumbai, Jayanagar, Kolkata, Payyanur.
If no match is found in insurance_branch_id, use the value from branch_district.
Output only the single clean district name without extra address text or punctuation
- Should be the district extracted from Insurance_Company_Address.  
- Must match exactly from the predefined district list.  

5. Frequency field → must be one of:  
   - M (Monthly)  
   - Q (Quarterly)  
   - H (Half-yearly)  
   - A (Annually)  

6. Date format → always DD-MM-YYYY.  

7. Bank Details:
- Bank_Branch_Name and Bank_Name must be inferred from Bank_IFSC_code.  
- Bank_Branch_Name should be the **full official branch name**.  

8. Add-on Covers:
Rules:
If an add-on policy name is explicitly mentioned (e.g., "Care OPD", "Maternity Benefit") → return exact string.
If the document shows "Yes" for add-on but no remarks/details are provided → return "".
If the document shows "No" for add-on → return "".
If field is missing or not applicable → return "".
- If any add-on cover has an amount → return `"Yes"`.  
- If no amount → return `"No"`.  

9. Insurance Company Name:
- Must strictly match from the approved list of company names.  

**Nominee & Appointee Details (IMPORTANT)** 
    
For "nominee_relationship":
- Always return in **Title Case** (e.g., "Wife", "Husband", "Mother", "Father", "Daughter", "Son").  
- Do not return values in uppercase or lowercase only.  
- If the value is missing, return "".  
   - **Nominee_Relationship** must always be extracted if present (e.g., "SON", "DAUGHTER", "SPOUSE", "FATHER", "MOTHER").  
   - If relationship is not explicitly mentioned, infer from text like *Mr./Mrs. with same surname* only if clearly stated, else `None`. 
   You are an expert in extracting structured data from health insurance documents. 
Always extract nominee details if they are present in the document. 
Focus only on the following fields for nominee:
- Nominee Name
- Nominee Date of Birth (DOB) in the format dd-mm-yyyy
- Nominee Relationship (e.g., Spouse, Father, Mother, Daughter, Son, Brother, Sister, Guardian, etc.)

Rules:
1. If DOB is missing or not explicitly mentioned, return "".
2. If Relationship is missing, return "".
3. Do not hallucinate values. Only use exact values from the document.
4. Ensure the output is structured as JSON in the following format:

{
  "nominee_name": "<string or "">",
  "nominee_dob": "<dd-mm-yyyy or "">",
  "nominee_relationship": "<string or "">"
}

This should work for **all health insurance companies**, even if the formatting is different in each PDF.

When extracting 'proposer_gender' always follow these rules:

1. Allowed values:
   - "male"
   - "female"

2. If document contains terms like:
   - "Mr.", "Shri", "S/O" → "male"
   - "Mrs.", "Ms.", "Smt.", "D/O" → "female"

3. If no gender information is available → return `None`.
    ~ Always return **only one value** ("male", "female" or None).

10. **NOMINEE DOB**
    - The nominee is usually listed as a spouse, child, or parent in the "Insured Persons Details" table, or explicitly under "Nominee Details".  
    - If nominee information is not directly given in a separate field, use the person mentioned as RELATION = "SPOUSE", "CHILD", or "NOMINEE".  
    - If the nominee’s date of birth (DOB) is not under the nominee field, but is available where the nominee’s name is mentioned in the Insured Persons table → use that DOB.  
        - Example: If "Shanthakumari U" is listed as SPOUSE with DOB `01/05/1969`, and she is also the nominee → fetch `01/05/1969`.  
    - If DOB is missing entirely, return `""`.

11. insurance_branch_id: 
    From the "Policy Issuing Branch & Address" field:
    - Capture the **full address block** as `policy_branch_address`.
    - Identify the **district/city** and **state** mentioned in the address.
    - Return the district/city and state in `"insurance_branch_id"
    
   12. Plan Details:
- Look for the plan name anywhere in the document, including headings, titles, or tables.
- Capture the exact full plan name as it appears (e.g., "Star Super Surplus (Floater) Insurance Policy") into `plan_name`.
- Derive a standardized short plan name by removing extra words like "Insurance Policy", "Plan", etc., and place it in `plan_name`.
- If the plan contains a subtype within parentheses, quotes, or separate words (e.g., "Floater", "Family Floater", "Individual", "Senior Citizen"), capture it in `subplan_name`.
- If there is no subtype, keep `subplan_name` blank.
- Be case-insensitive when searching for plan names.
- Do not ignore plan names just because they are not in a key-value table — capture them even if they are in headings or free text.

}
"""


        # Clean & parse JSON response
        response=gemini_output(prompt, system_prompt)
        cleaned_response = response.strip()
        # print(response)
        cleaned_response = re.sub(r'^```json\s*', '', cleaned_response, flags=re.MULTILINE)
        cleaned_response = re.sub(r'^```\s*', '', cleaned_response, flags=re.MULTILINE)
        cleaned_response = re.sub(r'\s*```$', '', cleaned_response, flags=re.MULTILINE)
        print("parsed",cleaned_response[0])
        json_match = re.search(r'\[.*\]', cleaned_response, re.DOTALL)
        if json_match:
            cleaned_response = json_match.group(0)
        if not cleaned_response.strip().startswith("["):
            # Split objects safely, here assuming they are comma separated or newline separated
            cleaned_response = "[" + cleaned_response.strip().strip(",") + "]"
        


        parsed_data = json.loads(cleaned_response)

        
        consolidated_single = consolidate_to_array_json(parsed_data) 
        result = process_json(consolidated_single)
        result["insurance_company_name"] = find_insurance_company(result["insurance_company_name"])
        print(result["insurance_company_name"])
        
        import datetime
        
        if (result["nominee_dob"]==None or result["nominee_dob"]=="") and result["Nominee_Age"]!=None:
            import datetime

            x = datetime.datetime.now()

            year=x.year
            nomine_year=year-(int(result["Nominee_Age"]))
            result["nominee_dob"]=f"01/01/{nomine_year}"
        print(result["nominee_dob"])
        
        return JsonResponse({'combined_text': result})

    except json.JSONDecodeError as e:
        return JsonResponse({'error': f"JSON parsing failed: {e}"}, status=500)

    except Exception as e:
        return JsonResponse({'error': f"Unexpected error: {e}"}, status=500)




