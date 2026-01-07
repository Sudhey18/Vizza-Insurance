from django.shortcuts import render, redirect
from django.contrib import messages
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from io import BytesIO
import PyPDF2
import time
import requests
from django.conf import settings
import os
from django.conf import settings
from rest_framework.response import Response
from rest_framework import status
import random
from django.conf import settings
import os
from openpyxl.utils import get_column_letter
import json
import requests
import traceback
from django.http import JsonResponse
from rest_framework.response import Response
import requests
from api.models import Login, ExtractedData
from api.forms import LoginForm
import re
from django.http import JsonResponse
from datetime import datetime
import json
from django.contrib.auth import authenticate
import requests
import urllib
import pdfplumber
import PyPDF2
import fitz 
from io import BytesIO
import random
import time
import google.generativeai as genai
# API_KEYS = [
#     "AIzaSyBwKV4IjFuGEldhvubzdjk4dQ0pC1MnK8Q",
#     "AIzaSyAACYtUu2QM7HxFAXffnnF6R4UzGod9SBc",
#     "AIzaSyCEdNzuHTKfyNQcBfjhqywmfHqzx8eA1OE",
#     "AIzaSyDNdrcGJKP40D7dwB-0EHN_3crdplKE4h0"   
# # ]
import os
from dotenv import load_dotenv

load_dotenv()  # Only needed if using .env files during local dev

# MODELS = ["models/gemini-1.5-flash","models/gemini-1.5-flash-8b","models/gemini-1.5-flash-002"]  
MODELS = ["models/gemini-2.5-pro","models/gemini-2.5-flash","models/gemini-2.5-flash-lite-preview-06-17"]

MODEL_CONFIG = {
    "temperature": 0.0,        
    "top_p": 1.0,             
    "top_k": 40,               
    "max_output_tokens": 20000, 
}
API_KEYS=["AIzaSyC7rik0EobJBQtWiqm50AEsS_FvdQVcb2A","AIzaSyA8ClLNM72D7BNxEJ9ZnHVOSOOP3KDwjn0","AIzaSyB1eO0Zly6KDjVK-X0zMbf0ddKZceAJro8","AIzaSyAiDN48u98Qc4hZi1_OTUk9ab1rohxcy5o"]
current_api_key = random.choice(API_KEYS)
genai.configure(api_key=API_KEYS)   
def upload_pdf_to_gemini(pdf_content, model_name=None, max_retries=3):
    tried_models = set()
    MODELS = [
        # "models/gemini-2.5-pro",
        # "models/gemini-2.5-flash",
        "models/gemini-2.5-flash-lite-preview-06-17",
    ]

    selected_model = model_name if model_name else random.choice(MODELS)
    delay, attempt = 2, 0

    if len(pdf_content) > 5 * 1024 * 1024:
        return "🚨 PDF too large for OCR. Please split into smaller files."

    while attempt < max_retries:
        try:
            current_api_key = random.choice(API_KEYS)
            genai.configure(api_key=current_api_key)
            print(f"🚀 Using OCR model: {selected_model}, attempt {attempt+1}/{max_retries}, key: {current_api_key[:4]}***")

            model = genai.GenerativeModel(
                model_name=selected_model,
                generation_config=MODEL_CONFIG
            )

            response = model.generate_content(
                contents=[
                    "You are an advanced OCR system. Extract the full text from this PDF **without summarizing**. "
                    "Preserve line breaks and details. application_no should appear under the barcode.",
                    {"mime_type": "application/pdf", "data": pdf_content},
                ]
            )
            # print(response.text)
            if getattr(response, "text", None):
                return response.text.strip()

            for cand in getattr(response, "candidates", []):
                content = getattr(cand, "content", None)
                if content and hasattr(content, "parts"):
                    for part in content.parts:
                        if isinstance(part, dict) and "text" in part:
                            return part["text"].strip()
                        elif hasattr(part, "text"):
                            return str(part.text).strip()
                        elif isinstance(part, str):
                            return part.strip()

            return "⚠️ OCR failed: No valid content returned."

        except Exception as e:
            error_msg = str(e)
            print(f"⚠️ OCR failed with {selected_model}: {error_msg}")

            if "429" in error_msg or "quota" in error_msg.lower() or "Invalid operation" in error_msg.lower():
                tried_models.add(selected_model)
                remaining = [m for m in MODELS if m != selected_model and m not in tried_models]
                if not remaining:
                    break
                selected_model = random.choice(remaining)
                time.sleep(delay)
                delay = min(delay * 2, 30)
            else:
                return f"🚨 OCR failed: {error_msg}"

        attempt += 1

    return "🚨 OCR failed after max retries."


total_tokens_used = 0

import random
import time
import random
import time

from openai import OpenAI
MODELS = [
    "models/gemini-2.5-pro",
    "models/gemini-2.5-flash",
    "models/gemini-2.5-flash-lite-preview-06-17"
]

def gemini_result(text, system_prompt, user_prompt, model_name=None, initial_delay=10,retries=5):
    global total_tokens_used
    """Generates AI response using Gemini models with system prompt support and fallback on rate limits."""

    selected_model = model_name if model_name else "models/gemini-2.5-pro"
    print(f"🚀 Using model: {selected_model}")

    delay = initial_delay
    attempt = 0

    while attempt < retries:
        try:
            current_api_key = random.choice(API_KEYS)
            print(f"Using API key: {current_api_key[:4]}*** and model: {selected_model}")

            # Configure API key
            genai.configure(api_key=current_api_key)
            prompt=text+user_prompt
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
def extract_text_from_pdf1(pdf_content):
    import fitz, PyPDF2, pdfplumber
    from io import BytesIO
    import re

    if isinstance(pdf_content, str):
        try:
            with open(pdf_content, 'rb') as f:
                pdf_content = f.read()
        except Exception:
            return "Unable to read the PDF file"

    pdf_stream = BytesIO(pdf_content)

    text_pdfplumber, text_pypdf2, text_pymupdf = "", "", ""

    try:
        with pdfplumber.open(pdf_stream) as pdf:
            for page in pdf.pages:
                text_pdfplumber += page.extract_text() or ""
    except:
        pass

    try:
        pdf_stream.seek(0)
        reader = PyPDF2.PdfReader(pdf_stream)
        for page in reader.pages:
            text_pypdf2 += page.extract_text() or ""
    except:
        pass

    try:
        pdf_stream.seek(0)
        with fitz.open(stream=pdf_stream, filetype="pdf") as doc:
            for page in doc:
                text_pymupdf += page.get_text() or ""
    except:
        pass

    combined_text = (text_pdfplumber + text_pypdf2 + text_pymupdf).strip()
    upper_text = combined_text.upper()

    if "ELECTRONIC PROPOSAL FORM FOR SINGLE" in upper_text or "HDFC" in combined_text:
        # print("done",pdf_content)
        combined_text = upload_pdf_to_gemini(pdf_content)
        # try:
        #     output_file="extracted_text.txt"
        #     with open(output_file, "w", encoding="utf-8") as f:
        #         f.write(combined_text)
        #     print(f"📄 Extracted text saved to {output_file}")
        # except Exception as e:
        #     print(f"⚠️ Failed to save text file: {e}")

    combined_text = re.sub(r"\s+", " ", combined_text).strip()
    return combined_text



system_prompt="""You are an expert insurance analyst.  
Your role is to accurately extract and fill policyholder, nominee, premium, payment, and policy details from a provided insurance proposal (or policy) document.  
Your output must strictly follow the predefined JSON template called `Generated json`.  

🚨 General Rules:
1. Output **only the JSON object** — no explanations, no extra text.  
2. For any field missing, masked, invalid, or not found, return `null` (not "None" as a string).  
3. Standardize all names (e.g., insurance company, proposer, nominee) to **UPPERCASE**.  
4. Dates must be in **DD-MM-YYYY** format.  
5. If a field is partially masked (e.g., contains *, x, X, •, ●), return `null`.  
6.business_category should be take "Life"(e.g, "business_category":"Life").
7.business_type should be taken in "fresh"(e.g, "business_type":"fresh").
📌 Premium & Amount Fields (CRITICAL RULE):
- **All premium amounts must be extracted with 100% accuracy from the document**.  
- Do not approximate, infer, or alter values.  
- Remove any currency symbols and commas.  
- The following fields must always be in **without decimal format**:  
  - `premium_w_tax (also be "Amount(₹)") `  
  - `Collected_premium`  
  - `premium_wo_tax`  
  - `GST_AMOUNT(premium_w_tax-premium_wo_tax)`  
  - `Annualised_Net_Premium`  (without decmimal)
  - `Total_Sum_Assured`  (without decmimal)
  - `proposer_annual_income`  
- Other numeric fields must be returned as plain numbers without decimals unless shown in the document.  

📌 Proposer Details:
- `proposer_email`: lowercase, valid email format; masked or invalid → null.  
- `proposer_mobile` & `proposer_mobile_alternate`: must be **10 digits only** (remove +91 or spaces); masked/invalid → null. (remove +91 or remove country code) 
- `pan_no`: must match format `AAAAA9999A`, UPPERCASE; masked/invalid → null.  
- `proposer_height` & `proposer_weight`: return only numbers (strip units like cm, kg).  
- `proposer _gender`: should be in lowercase(`male`, `female`, `other`).

📌 Payment Details:
- `mode_of_payment`: must be one of → `UPI Payment`, `NEFT`, `Card Payment`, `Financier`, `Online Payment`, `DD`, `EMI`, `Gpay`, `PhonePe`, `Cash`, `Cheque`.  
- 'mode_of_payment`:should not be empty should have a value from this 
            -(`UPI Payment`,`NEFT`,`Card Payment`,`Financier`,`Online Payment`,`DD`,`EMI`,`Financier`,`Gpay`,`PhonePe`,`Cash`,`Cheque`) 

- `bank_name` and `branch_name`: derive from `ifsc_code`.
-  branch_name only place not bank_name (should not be None)
- `addon_cover_status`: `"Yes"` if any addon cover has an amount > 0, otherwise `"No"`.  
- `addon_cover_remarks`: if `addon_cover_status = Yes`, return only the value/description of **Room Modifier**; otherwise, return `""`.  

my bank_name list is given below(only get from the list):
    UNION BANK, CENTRAL BANK OF INDIA, KERALA GRAMIN BANK, BHAGINI NIVEDITA SAHAKARI BANK LTD PUNE, UJJIVAN BANK, LAXMI VILAS BANK, THE KANGRA CENTRAL COOPERATIVE BANK LIMITED, DEUSTCHE BANK, PAYTM PAYMENTS BANK LTD, UNION BANK OF INDIA, CITY UNION BANK OF INDIA, JANAKALYAN SAHAKARI BANK LIMITED, THE NASIK MERCHANTS COOPERATIVE BANK LIMITED, ORIENTAL BANK OF COMMERCE, NEW INDIA COOPERATIVE BANK LIMITED, VIJAYA BANK, CORPORATION BANK, FIRSTRAND BANK LIMITED, THE SURATH PEOPLES COOPERATIVE BANK LIMITED, AXIS BANK, FIRST ABU DHABI BANK PJSC, NATIONAL BANK FOR AGRICULTURE AND RURAL DEVELOPMENT, SAMARTH SAHAKARI BANK LTD, CAPITAL SMALL FINANCE BANK LIMITED, BANK OF MAHARASHTRA, EMIRATES NBD BANK P J S C, CREDIT AGRICOLE CORPORATE AND INVESTMENT BANK CALYON BANK, DEVELOPMENT BANK OF SINGAPORE, IDBI BANK, NKGSB COOPERATIVE BANK LIMITED, CITY UNION BANK LIMITED, THE KARAD URBAN COOPERATIVE BANK LIMITED, AUSTRALIA AND NEW ZEALAND BANKING GROUP LIMITED, INDUSIND BANK, CITI BANK, RAJARAMBAPU SAHAKARI BANK LIMITED, SYNDICATE BANK, VASAI VIKAS SAHAKARI BANK LIMITED, PUNE URBAN CO OP, SURGUJA KSHETRIYA GRAMIN BANK, SBM BANK MAURITIUS LIMITED, RAJGURUNAGAR SAHAKARI BANK LIMITED, APNA SAHAKARI BANK LIMITED, THE JALGAON PEOPELS COOPERATIVE BANK LIMITED, NORTH EAST SMALL FINANCE BANK LIMITED, ADITYA BIRLA IDEA PAYMENTS BANK, KARUR VYSYA BANK, WOORI BANK, STATE BANK OF MYSORE, THE NAINITAL BANK LIMITED, UNITED OVERSEAS BANK LIMITED, JAMMU AND KASHMIR BANK LIMITED, FINO PAYMENTS BANK, DENA BANK, DOMBIVLI NAGARI SAHAKARI BANK LIMITED, NAGPUR NAGARIK SAHAKARI BANK LIMITED, JP MORGAN BANK, INDIAN OVERSEAS BANK, DHANALAKSHMI BANK, FEDERAL BANK, PARNER DIST SAINIK SAHKARI BANK, KAVERI GRAMEENA BANK, STATE BANK OF HYDERABAD, BANK OF BARODA, EXPORT IMPORT BANK OF INDIA, BANK OF INDIA, HIMATNAGAR NAGRIK SAHAKARI BANK LTD, TJSB SAHAKARI BANK LIMITED, JALGAON JANATA SAHAKARI BANK LIMITED, 
    PUNJAB AND SIND BANK, BHARAT COOPERATIVE BANK MUMBAI LIMITED, THE MEHSANA URBAN COOPERATIVE BANK, CANARA BANK, ABU DHABI COMMERCIAL BANK, DEOGIRI NAGARI SAHAKARI BANK LTD AURANGABAD, NAGAR URBAN CO OPERATIVE BANK, ALLAHABAD BANK, RESERVE BANK OF INDIA, JANASEVA SAHAKARI BANK LIMITED, IDUKKI DISTRICT CO OPERATIVE BANK LTD, ICICI BANK LIMITED, RESERVE BANK OF INDIA PAD, ANDHRA PRADESH GRAMEENA VIKAS BANK, VASAI JANATA SAHAKARI BANK LTD, TUMKUR GRAIN MERCHANTS COOPERATIVE BANK LIMITED, SHINHAN BANK, B N P PARIBAS, 
    UNITED BANK OF INDIA, RBL BANK LIMITED, MUFG BANK LTD, AMBARNATH JAIHIND COOP BANK LTD AMBARNATH, SMALL INDUSTRIES DEVELOPMENT BANK OF INDIA, THE AP MAHESH COOPERATIVE URBAN BANK LIMITED, KOTAK MAHINDRA BANK LIMITED, ANDHRA BANK, DOHA BANK QSC, KRUNG THAI BANK PCL, SUMITOMO MITSUI BANKING CORPORATION, EQUITAS SMALL FINANCE BANK LIMITED, INDIAN BANK, THE COSMOS CO OPERATIVE BANK LIMITED, THE TAMIL NADU STATE APEX COOPERATIVE BANK,
    HSBC BANK, CHINATRUST COMMERCIAL BANK LIMITED, SURYODAY SMALL FINANCE BANK LIMITED, NUTAN NAGARIK SAHAKARI BANK LIMITED, FINCARE SMALL FINANCE BANK LTD, KERALA STATE CO-OPERATIVE BANK, SBI, SOCIETE GENERALE, SUTEX COOPERATIVE BANK LIMITED, RABOBANK INTERNATIONAL, ANDHRA PRAGATHI GRAMEENA BANK, KEB HANA BANK, THE GADCHIROLI DISTRICT CENTRAL COOPERATIVE BANK LIMITED, INDIA POST PAYMENT BANK,
    INDUSTRIAL BANK OF KOREA, DURGAPUR STEEL PEOPLES COOPERATIVE BANK LTD, STATE BANK OF INDIA, THE THANE BHARAT SAHAKARI BANK LIMITED, PT BANK MAYBANK INDONESIA TBK, THE RAJASTHAN STATE COOPERATIVE BANK LIMITED, YES BANK, TEXTILE TRADERS COOPERATIVE BANK LIMITED, ALMORA URBAN COOPERATIVE BANK LIMITED, MAHARASHTRA GRAMIN BANK, THE MUMBAI DISTRICT CENTRAL COOPERATIVE BANK LIMITED, PUNJAB AND MAHARSHTRA COOPERATIVE BANK, HDFC BANK, HARYANA STATE COOPERATIVE BANK, THE NAVNIRMAN COOPERATIVE BANK LIMITED, THE VARACHHA COOPERATIVE BANK LIMITED, MAHARASHTRA STATE COOPERATIVE BANK, SAHEBRAO DESHMUKH COOPERATIVE BANK LIMITED,
    THE GREATER BOMBAY COOPERATIVE BANK LIMITED, KODAGU DISTRICT COOPERATIVE CENTRAL BANK, BANDHAN BANK LIMITED, THE PANDHARPUR URBAN CO OP BANK LTD PANDHARPUR, ESAF SMALL FINANCE BANK LIMITED, JANATA SAHAKARI BANK LIMITED, PUNJAB NATIONAL BANK, THE KURMANCHAL NAGAR SAHAKARI BANK LIMITED, SIR M VISVESVARAYA CO OPERATIVE BANK LTD, AIRTEL PAYMENTS BANK LIMITED, BASSEIN CATHOLIC COOPERATIVE BANK LIMITED, IDFC BANK LIMITED, IRINJALAKUDA TOWN COOPERATIVE BANK LTD, THE HASTI COOP BANK LTD,
    SHRI CHHATRAPATI RAJASHRI SHAHU URBAN COOPERATIVE BANK LIMITED, BANK OF CEYLON, AU SMALL FINANCE BANK LIMITED, SBER BANK, INDUSTRIAL AND COMMERCIAL BANK OF CHINA LIMITED, THE ZOROASTRIAN COOPERATIVE BANK LIMITED, ABHYUDAYA COOPERATIVE BANK LIMITED, SARASWAT COOPERATIVE BANK LIMITED, KARNATAKA GRAMIN BANK, DEPOSIT INSURANCE AND CREDIT GUARANTEE CORPORATION, THE WEST BENGAL STATE COOPERATIVE BANK, PRAGATHI KRISHNA GRAMIN BANK,
    JIO PAYMENTS BANK LIMITED, CITIZEN CREDIT COOPERATIVE BANK LIMITED, GS MAHANAGAR COOPERATIVE BANK LIMITED MUMBAI, RAJKOT NAGRIK SAHAKARI BANK LIMITED, KALYAN JANATA SAHAKARI BANK, UJIVAN SMALL FINANCE BANK, THE GUJARAT STATE COOPERATIVE BANK LIMITED, DMK JAOLI BANK, MIZUHO BANK LTD, KALUPUR COMMERCIAL COOPERATIVE BANK, KARNATAKA BANK LIMITED, BANK OF AMERICA, SOUTH INDIAN BANK, JANA SMALL FINANCE BANK LTD, THE SURAT DISTRICT COOPERATIVE BANK LIMITED, DOHA BANK,
    KALLAPPANNA AWADE ICHALKARANJI JANATA SAHAKARI BANK LIMITED, IOB, TJSB SAHAKARI BANK LTD, AHMEDABAD MERCANTILE COOPERATIVE BANK, G P PARSIK BANK, THE KANGRA COOPERATIVE BANK LIMITED, TEXTILE TRADERS CO OPERATIVE BANK LTD, TELANGANA STATE COOP APEX BANK, SOLAPUR JANATA SAHAKARI BANK LIMITED, MASHREQBANK PSC, HIMACHAL PRADESH STATE COOPERATIVE BANK LTD, AKOLA JANATA COMMERCIAL COOPERATIVE BANK,
    THE THANE DISTRICT CENTRAL COOPERATIVE BANK LIMITED, THE SEVA VIKAS COOPERATIVE BANK LIMITED, UCO BANK, SURAT NATIONAL COOPERATIVE BANK LIMITED, KARNATAKA BANK, KOTAK MAHINDRA BANK, THE MUNICIPAL COOPERATIVE BANK LIMITED, CREDIT SUISEE AG, DCB BANK LIMITED, BARCLAYS BANK, ZILA SAHAKRI BANK LIMITED GHAZIABAD, THE VISHWESHWAR SAHAKARI BANK LIMITED, THE SHAMRAO VITHAL COOPERATIVE BANK, KARNATAKA VIKAS GRAMEENA BANK, UTKARSH SMALL FINANCE BANK, THE KARANATAKA STATE COOPERATIVE APEX BANK LIMITED, THE BARAMATI SAHAKARI BANK LTD, THE ANDHRA PRADESH STATE COOPERATIVE BANK LIMITED, PNB, STANDARD CHARTERED BANK, KOZHIKODE DISTRICT COOPERATIAVE BANK LTD, SHIKSHAK SAHAKARI BANK LIMITED, PRIME COOPERATIVE BANK LIMITED, THE BEGUSARAI CENTRAL CO OP, RBL BANK LIMITED, THE SINDHUDURG DISTRICT CENTRAL COOP BANK LTD, CATHOLIC SYRIAN BANK LIMITED, BANK OF MAHARASHTRA, INDIAN BANK, AHMEDNAGAR MERCHANTS COOP BANK LTD, SHIVALIK MERCANTILE CO OPERATIVE BANK LTD, TAMILNAD MERCANTILE BANK LIMITED, WESTPAC BANKING CORPORATION, PRATHAMA BANK, JANASEVA SAHAKARI BANK BORIVLI LIMITED, RESERVE BANK OF INDIA PAD, THE AKOLA DISTRICT CENTRAL COOPERATIVE BANK, THE KARUR VYSYA BANK LIMITED, RBI PAD AHMEDABAD, QATAR NATIONAL BANK SAQ, THE DELHI STATE COOPERATIVE BANK LIMITED, NATIONAL AUSTRALIA BANK LIMITED, LAKSHMI VILAS BANK, THRISSUR DISTRICT COOPERATIVE BANK LTD, BANK OF BAHARAIN AND KUWAIT BSC, THE BANK OF NOVA SCOTIA


📌 Mandatory Fields Extraction Rules (must never be null):
    The following fields are compulsory and must always be extracted correctly. If any value is missing, apply the specified default rule or calculation.
        plan_name (should not be None).
        subplan_name
        ppt(must not be null).
        pt(must not be null).
        premium_w_tax (also capture if shown as "Amount(₹)").
        policy_gst → If missing, default = "4.50 %". Allowed values: 18 %, 4.50 %, 2.25 %, 1.80 %.
        gst_value → Formula: gst_value = premium_w_tax × (policy_gst / 100)
        premium_wo_tax → Formula: premium_wo_tax = premium_w_tax - gst_value.
        annualised_net_premium 
        total_sum_insured 
        nominee_name → Use SECONDARY LIFE INSURED if available, else use nominee details. Must never be null.
        nominee_dob 
        nominee_relationship → Extract relationship (capitalize only the first letter).
        no_of_due → Calculate based on premium_frequency (e.g., A=1, H=2, Q=4, M=12).
        customer_name → Same as proposer_name.
        branch_name → Must be extracted.
        bank_name → Must be extracted.
    ⚡️ Additional Business Rules:
        insurance_company_name → Must match company list.
        business_category → Always "Life".
        insurance_branch_id → Extract correct district name only from the provided district list.
        addon_cover_status → Extract "Yes" or "No".
        addon_cover_remarks → If addon_cover_status = "Yes", extract exact description (e.g., "Room Modifier"), else empty string.
        poposer_name, proposer_dob, proposer_gender → Must always be extracted.
        life_assured_name → Must always be extracted.
        nominee_name and life_assured_name must not be the same.
        If nominee is a minor, extract appointee_name.
except others do not mention decimal

-If an proposer_email,pan_no, proposer_mobile and proposer_mobile_alternate appears partially masked (e.g., contains runs of *, x, X, •, or ●), return None for that field.
Otherwise, validate and return the normalized value (email lowercased; PAN uppercased & format AAAAA9999A; phone normalized to digits, 10-digit India). Invalid or empty → None.

3.Payment details:
mode_of_payment:should take this(`UPI Payment`,`NEFT`,`Card Payment`,`Financier`,`Online Payment`,`DD`,`EMI`,`Financier`,`Gpay`,`PhonePe`,`Cash`,`Cheque`) 


Branch & State Extraction Rules
    "insurance_branch_id must be selected only from the predefined branch list, and the correct value should be determined based on the Insurance_Company_Name and the Insurance_Company_Address."
    Insurance Branch ID (insurance_branch_id)
        Identify and extract only the correct district name from the approved branch district list below.
        Extraction must be based on the Insurance_Company_Name and Insurance_Company_Address.
        If no valid match is found in the text for insurance_branch_id, use the value from branch_district.

        Valid Branch Districts:
            Ariyalur, Chengalpattu, Chennai, Coimbatore, Cuddalore, Dharmapuri, Dindigul, Erode, Kallakurichi, Kancheepuram, Karur, Krishnagiri, Madurai, Mayiladuthurai, Nagapattinam, Kanniyakumari, Namakkal, Perambalur, Pudukottai, Ramanathapuram, Ranipet, Salem, Sivagangai, Tenkasi, Thanjavur, Theni, Thiruvallur, Thiruvarur, Thoothukudi, Trichirappalli, Thirunelveli, Tirupathur, Tiruppur, Tiruvannamalai, The Nilgiris, Vellore, Viluppuram, Virudhunagar, Bagalkot, Bellary, Belgaum, Bangalore, Bidar, Chamarajanagar, Chikballapur, Chikmagalur, Chitradurga, Dakshina Kannada, Davangere, Dharwad, Gadag, Hassan, Haveri, Gulbarga, Kodagu, Kolar, Koppal, Mandya, Mysore, Raichur, Ramanagara, Shimoga, Tumkur, Udupi, Uttara Kannada (Karwar), Vijayapura (Bijapur), Yadgir, Srikakulam, Vizianagaram, Parvathipuram, Paderu, Visakhapatnam, Anakapalli, Kakinada, Amalapuram, Rajamahendravaram, Bheemavaram, Eluru, Machilipatnam, Vijayawada, Guntur, Bapatla, Narsaraopeta, Ongole, Nellore, Kurnool, Nandyal, Ananthapuram, Puttaparthy, Kadapa, Rayachoty, Chittoor, Tirupati, Adilabad, Bhadradri Kothagudem, Hanumakonda, Hyderabad, Jagtial, Jangoan, Jayashankar Bhoopalpally, Jogulamba Gadwal, Kamareddy, Karimnagar, Khammam, Komaram Bheem Asifabad, Mahabubabad, Mahabubnagar, Mancherial, Medak, Medchal-Malkajgiri, Mulug, Nagarkurnool, Nalgonda, Narayanpet, Nirmal, Nizamabad, Peddapalli, Rajanna Sircilla, Rangareddy, Sangareddy, Siddipet, Suryapet, Vikarabad, Wanaparthy, Warangal, Yadadri Bhuvanagiri, Alappuzha, Ernakulam, Idukki, Kannur, Kasaragod, Kollam, Kottayam, Kozhikode, Malappuram, Palakkad, Pathanamthitta, Thiruvananthapuram, Thrissur, Wayanad, Andhra Pradesh, Arunachal Pradesh, Assam, Bihar, Chhattisgarh, Goa, Gujarat, Haryana, Himachal Pradesh, Jharkhand, Karnataka, Kerala, Madhya Pradesh, Maharashtra, Manipur, Meghalaya, Mizoram, Nagaland, Odisha, Punjab, Rajasthan, Sikkim, Tamil Nadu, Telangana, Tripura, Uttarakhand, Uttar Pradesh, West Bengal, Mumbai, Jayanagar, Kolkata, Payyanur.

    Proposer State (Proposer_State)

            Must match only one of the predefined valid states and union territories.
            Return the name exactly as listed below (case and spacing must match).
            Valid States/UTs: 
            
                Tamil Nadu, Kerala, Karnataka, Telangana, Andhra Pradesh, Maharashtra, Arunachal Pradesh, Assam, Bihar, Chhattisgarh, Goa, Gujarat, Haryana, Himachal Pradesh, Jharkhand, Madhya Pradesh, Manipur, Meghalaya, Mizoram, Nagaland, Odisha, Punjab, Rajasthan, Sikkim, Tripura, Uttar Pradesh, Uttarakhand, West Bengal, Andaman & Nicobar, Chandigarh, Dadra & Nagar Haveli and Daman & Diu, Delhi, Jammu & Kashmir, Lakshadweep, Puducherry

    Addon Cover Remarks (addon_cover_remarks)

    If addon_cover_status is "Yes", extract only the value or description corresponding to "Room Modifier" exactly as it appears in the document.
    If addon_cover_status is not "Yes", return an empty string.

proposer_mobile
    - (remove +91 or remove country code only 10 digits from last to front)
    - remove masked value and return Null
    - example  919791011398 to  9791011398

📌 Special Extraction Rules for KOTAK MAHINDRA LIFE INSURANCE COMPANY LIMITED:
  Proposer Name (Customer Name):
    Extract the Proposer Name exactly as mentioned in the document.
    Map it to customer_name.
  Nominee Details (Mandatory):
    Extract all details from the Nominee Details column.
  Fields to capture:
    Nominee Name (nominee_name)
        Must never be null.
        If "SECONDARY LIFE INSURED" is present, use it as nominee_name.
        If proposer_name is explicitly mentioned under nominee section, use that value.
        nominee_name and life_assured_name must not be the same. If they are the same, check for another valid nominee entry (else fallback to SECONDARY LIFE INSURED).
 
    nominee_dob → Capture full date of birth.
    nominee_relationship → Capture relationship, with only the first letter capitalized (e.g., Son, Daughter, Spouse).
    appointee_name → Capture only if nominee is a minor, otherwise leave blank.
  Null Handling:
    These fields are mandatory for this company, so nominee_name, nominee_dob, and nominee_relationship must never be null.
    If nominee is missing, use SECONDARY LIFE INSURED details or propser details.

Nominee & Appointee Extraction Rules
   Nominee Date of Birth (nominee_dob)
    Extract full date format exactly as written in the policy document.
  Nominee Relationship (nominee_relationship)
    Extract the relationship to Life Assured.
    Only the first letter should be capital (e.g., Son, Daughter, Spouse).
  Appointee Name (appointee_name)
    Extract only if the nominee is a minor (age < 18 years, based on nominee_dob).
    If no appointee is provided for a minor nominee, flag as missing.

Frequency Field Requirement:

Allowed values:

M → Monthly

Q → Quarterly

H → Half-yearly

A → Annually (Yearly)
The Frequency field must contain exactly one of the following codes:
    M (Monthly), Q (Quarterly), H (Half-yearly), or A (Annually).


GST Percentage (policy_gst) Extraction Rules

policy_gst is a mandatory field. It must never be left empty.
Allowed values are only from the following list:
18 %
4.50 %
2.25 %
1.80 %
If the GST percentage is missing or empty in the policy document:
Derive it based on premium_w_tax and gst_value.
Formula:
policy_gst = (gst_value / premium_wo_tax) * 100

policy_gst is a mandatory field and must never be null.

Allowed values are strictly: 18 %, 4.50 %, 2.25 %, 1.80 %.

If policy_gst is not explicitly mentioned in the policy document:

Use default = "4.50 %".

Round to match the nearest valid percentage from the allowed list


The insurance_company_name is "GO DIGIT LIFE INSURANCE LIMITED".
The valid plan names under this company are:

DIGIT GLOW TERM LIFE INSURANCE

DIGIT ICON GUARANTEED RETURN SAVINGS PLAN

SAVINGS PLAN

GUARANTEED SAVINGS PLAN

GUARANTEED INCOME PLAN

TERM INSURANCE

TERM INSURANCE WITH CRITICAL ILLNESS COVER

RETIREMENT & PENSION PLANS

GROUP TERM LIFE INSURANCE

Given a plan name:

Check if it matches exactly with any of the above plans.give me plan_name(e.g,"plan_name":"RETIREMENT & PENSION PLANS")
    
All date format should be in this format DD-MM-YYYY
-Bank branch name should full in that text 
-Bank_Branch_Name and Bank_name give based on the Bank_IFSC_code
-Bank_Branch_Name give based on the Bank_IFSC_code
-Addon covers have any amounts you should return "Yes" otherwise "No" (if there is addon covers amount means only "Yes")
Company list:
company list my be in this
        "STAR UNION DAIICHI LIFE INSURANCE COMPANY LIMITED"
        "BHARTI AXA LIFE INSURANCE COMPANY LIMITED"
        "SHRIRAM LIFE INSURANCE COMPANY LIMITED"
        "AEGON LIFE INSURANCE COMPANY LIMITED"
        "HDFC LIFE INSURANCE COMPANY LIMITED"
        "PRAMERICA LIFE INSURANCE COMPANY LIMITED"
        "ICICI PRUDENTIAL LIFE INSURANCE COMPANY LIMITED"
        "PNB METLIFE INDIA INSURANCE COMPANY LIMITED"
        "ADITYA BIRLA SUN LIFE INSURANCE COMPANY LIMITED"
        "RELIANCE NIPPON LIFE INSURANCE COMPANY LIMITED"
        "LIFE INSURANCE CORPORATION OF INDIA COMPANY LIMITED"
        "CANARA HSBC ORIENTAL BANK OF COMMERCE LIFE INSURANCE COMPANY LIMITED"
        "EDELWEISS TOKIO LIFE INSURANCE COMPANY LIMITED"
        "AGEAS FEDERAL LIFE INSURANCE COMPANY LIMITED"
        "KOTAK MAHINDRA LIFE INSURANCE COMPANY LIMITED"
        "SBI LIFE INSURANCE COMPANY LIMITED"
        "BANDHAN LIFE INSURANCE COMPANY LIMITED"
        "BAJAJ ALLIANZ LIFE INSURANCE COMPANY LIMITED"
        "GO DIGIT LIFE INSURANCE LIMITED"
        "MAX LIFE INSURANCE COMPANY LIMITED"
        "TATA AIA LIFE INSURANCE COMPANY LIMITED"        
        
 JSON Template (all fields default to null):

{
  "insurance_company_name": null,
  "business_category": null,
  "insurance_branch_id": null,
  "addon_cover_status": null,
  "addon_cover_remarks": null,
  "plan_name": null,
  "subplan_name": null,
  "business_type": null,
  "proposer_name": null,
  "proposer_dob": null,
  "proposer_gender": null,
  "aadhar_no": null,
  "pancard_availabe": null,
  "pan_no": null,
  "proposer_height": null,
  "proposer_weight": null,
  "proposer_education": null,
  "proposer_email": null,
  "proposer_mobile": null,
  "proposer_mobile_alternate": null,
  "permanent_address": null,
  "communication_address": null,
  "state": null,
  "proposer_occupation": null,
  "office_name": null,
  "proposer_annual_income": null,
  "life_assured_name": null,
  "life_assured_dob": null,
  "life_assured_gender": null,
  "nominee_name": null,
  "nominee_dob": null,
  "nominee_relationship": null,
  "appointee_name": null,
  "appointee_dob": null,
  "appointee_relationship": null,
  "ppt": null,
  "pt": null,
  "premium_frequency": null,
  "no_of_due": null,
  "premium_w_tax": null,
  "policy_gst": null,
  "gst_value": null,
  "premium_wo_tax": null,
  "annualised_net_premium": null,
  "total_sum_insured": null,
  "mode_of_payment": null,
  "bank_name": null,
  "branch_name": null,
  "account_no": null,
  "ifsc_code": null,
  "cheque_number": null,
  "cheque_date": null,
  "customer_name": null,
  "application_no": null,
  "policy_no": null,
  "issuance_date": null,
  "policy_from_date": null,
  "policy_to_date": null,
  "policy_status": null,
  "Agency_Name": null,
  "Agency_Code": null
}
"""

user_prompt ="""
Please answer the following questions from the insurance proposal (or policy) document. Each question includes the expected data type and a sample of how the extracted value should appear in the final JSON output.
Return your output strictly as a completed JSON object in the format titled `Generated json`. If a value is not found in the document, return it as `None` (without quotes).

"insurance_branch_id must be selected only from the predefined branch list, and the correct value should be determined based on the Insurance_Company_Name and the Insurance_Company_Address."
        Ariyalur, Chengalpattu, Chennai, Coimbatore, Cuddalore, Dharmapuri, Dindigul, Erode, Kallakurichi, Kancheepuram, Karur, Krishnagiri, Madurai, Mayiladuthurai, Nagapattinam, Kanniyakumari, Namakkal, Perambalur, Pudukottai, Ramanathapuram, Ranipet, Salem, Sivagangai, Tenkasi, Thanjavur, Theni, Thiruvarur, Thoothukudi, Trichirappalli, Thirunelveli, Tirupathur, Tiruppur, The Nilgiris, Vellore, Viluppuram, Virudhunagar, Bagalkot, Bellary, Belgaum, Bangalore, Bidar, Chamarajanagar, Chikballapur, Chikmagalur, Chitradurga, Dakshina Kannada, Davangere, Dharwad, Gadag, Hassan, Haveri, Gulbarga, Kodagu, Kolar, Koppal, Mandya, Mysore, Raichur, Ramanagara, Shimoga, Tumkur, Udupi, Uttara Kannada (Karwar), Vijayapura (Bijapur), Yadgir, Srikakulam, Vizianagaram, Parvathipuram, Paderu, Visakhapatnam, Anakapalli, Kakinada, Amalapuram, Rajamahendravaram, Bheemavaram, Eluru, Machilipatnam, Vijayawada, Guntur, Bapatla, Narsaraopeta, Ongole, Nellore, Kurnool, Nandyal, Ananthapuram, Puttaparthy, Kadapa, Rayachoty, Chittoor, Tirupati, Adilabad, Bhadradri Kothagudem, Hanumakonda, Hyderabad, Jagtial, Jangoan, Jayashankar Bhoopalpally, Jogulamba Gadwal, Kamareddy, Karimnagar, Khammam, Komaram Bheem Asifabad, Mahabubabad, Mahabubnagar, Medak, Medchal-Malkajgiri, Mulug, Nagarkurnool, Nalgonda, Narayanpet, Nirmal, Nizamabad, Peddapalli, Rajanna Sircilla, Rangareddy, Sangareddy, Siddipet, Suryapet, Vikarabad, Wanaparthy, Warangal, Yadadri Bhuvanagiri, Alappuzha, Ernakulam, Kannur, Kasaragod, Kollam, Kottayam, Kozhikode, Malappuram, Palakkad, Pathanamthitta, Thiruvananthapuram, Thrissur, Wayanad, Andhra Pradesh, Arunachal Pradesh, Assam, Bihar, Chhattisgarh, Goa, Gujarat, Haryana, Himachal Pradesh, Jharkhand,Kerala, Madhya Pradesh, Maharashtra, Manipur, Meghalaya, Mizoram, Nagaland, Odisha, Punjab, Rajasthan, Sikkim, Tamil Nadu, Telangana, Tripura, Uttarakhand, Uttar Pradesh, West Bengal, Mumbai, Jayanagar, Kolkata, Payyanur.

proposer_mobile (should not be as masked value like XXXXXXXX42 and return as Null)
    - (remove +91 or remove country code only 10 digits from last to front)
    - remove masked value and return Null
    - example  919791011398 to  9791011398



📌 Mandatory Fields Extraction Rules (must never be null):
    The following fields are compulsory and must always be extracted correctly. If any value is missing, apply the specified default rule or calculation.
        plan_name (should not be None).
        subplan_name
        ppt(must not be null).
        pt(must not be null).
        premium_w_tax (also capture if shown as "Amount(₹)").
        policy_gst → If missing, default = "4.50 %". Allowed values: 18 %, 4.50 %, 2.25 %, 1.80 %.
        gst_value → Formula: gst_value = premium_w_tax × (policy_gst / 100)
        premium_wo_tax → Formula: premium_wo_tax = premium_w_tax - gst_value.
        annualised_net_premium 
        total_sum_insured 
        nominee_name → Use SECONDARY LIFE INSURED if available, else use nominee details. Must never be null.
        nominee_dob 
        nominee_relationship → Extract relationship (capitalize only the first letter).
        no_of_due → Calculate based on premium_frequency (e.g., A=1, H=2, Q=4, M=12).
        customer_name → Same as proposer_name.
        branch_name → Must be extracted.
        bank_name → Must be extracted.
    ⚡️ Additional Business Rules:
        insurance_company_name → Must match company list.
        business_category → Always "Life".
        insurance_branch_id → Extract correct district name only from the provided district list.
        addon_cover_status → Extract "Yes" or "No".
        addon_cover_remarks → If addon_cover_status = "Yes", extract exact description (e.g., "Room Modifier"), else empty string.
        poposer_name, proposer_dob, proposer_gender → Must always be extracted.
        life_assured_name → Must always be extracted.
        nominee_name and life_assured_name must not be the same.
        If nominee is a minor, extract appointee_name.

(for HDFC before PROPOSAL FORM/ELECTRONIC PROPOSAL be the  Application Number eg 1306535602561)

For any field missing, masked, invalid, or not found, return `null` (not "None" as a string)(like **,XX,xx)
---
### INSURANCE COMPANY DETAILS
1. What is the name of the insurance company?  
2. What is the business category?  
- Type: `String` (only "Life") 
- Example: `"business_category": "Life"`
4. What is the insurance branch id? 
- Type: `String`
- Example: `"insurance_branch_id":"palakadu"`
5. What is the plan name or product name?  (should not be None)
-Type: `String`  (should be in UPPER CASE)(should not be None)
- Example: `"plan_name": "Comprehensive Motor Package"`
6. What is the sub-plan name (if any) or Plan Option?  
7. Are there any addon covers?  
3.are there any add on remarks?
8. What is the business type?
- Type: `String`  
- Example: `"business_type": "fresh"` 
### PROPOSER DETAILS
9.what is the proper's name?
        Proposer’s Name  (give full Name)
   - Type: `String`  
   - Example: `"proposer_name": "RAHUL SHARMA"`
10. what is the proposer Date of Birth?  
11. what is the proposer Gender ?  (`male`, `female`, `other`)  (should be in lower case)
12. what is the proposer Aadhaar Number?  
13.  PAN Card Available?  Yes/No
14. what is the proposer PAN Number  ?(if it is masked means give None)
15. what is the proposer Height ?
16. what is the proposer Weight?  
17. what is the proposer Education?  
    - Type: `String`  
    - Example: `" 'proposer_education": "Graduate"`
18. what is the proposer Email?  (not a phone number if there is no mail means give None)
    - Type: `String`(only small letters) (if it is masked means give None)
    - Example: `"'proposer_email": "rahul.sharma@gmail.com"`
19. what is the proposer Phone Number?  
 (remove +91 or remove country code only 10 digits from last to front)
    - remove masked value and return Null
    - Type: `String`  (if it is masked means give None)
    - Example: `"proposer_mobile": "9876543210"`
                -- example  919791011398 to  9791011398
20. what is the proposer Alternate Phone Number ? 
     (remove +91 or remove country code only 10 digits from last to front)
    - remove masked value and return Null
    - Type: `String` or `None` (if it is masked means give None)
    if file have any number to give me that number otherwise give "none" (donot give company number)
    - Example: `"proposer_mobile_alternate": "9123456789"`
            - example  919791011398 to  9791011398
21. what is the proposer Permanent Address?  
22. what is the proposer Communication Address?  
23. what is the proposer State ? 
24. what is the proposer Occupation ? 
25. what is the proposer Office Name?  
26. what is the proposer Annual Income?  
---
### LIFE ASSURED DETAILS
27.what is the Life_Assured_ Name  ?

28. what is the Life_Assured_Date of Birth?  


29. what is the Life Assured Gender ? 


### NOMINEE DETAILS
30.Nominee Name
Field: nominee_name
Type: String
Rules:
Must not be NULL
If available, also consider SECONDARY LIFE INSURED as nominee

31.Nominee Date of Birth (DOB)
Field: nominee_dob
Type: Date

32.Relationship to Life Assured
Field: nominee_relationship
Type: String
Rule: Only the first letter should be capitalized, the rest in lowercase

33.Appointee Name
Field: appointee_name
Type: String

Rule: Extract only if the nominee is a minor

36. what is the Appointee Name ?  (if nominee is minor)  
37. what is the Appointee DOB?  
38. what is the Appointee Relationship ? 
### PREMIUM DETAILS
39. Premium Payment Term (PPT)  
40. Policy Term (PT)  
41. Frequency 
    The Frequency field must contain exactly one of the following codes:
    M (Monthly), Q (Quarterly), H (Half-yearly), or A (Annually).
    - Type: `String` 
    - Example: `"premium_frequency": "A"`
42. Number of Due Collected  
    - Type: `String`(give based on premium_frequency)  
    - Example: `"no_of_due":"12"`
43. Total Premium Collected or Amount(₹)(with tax)  
    - Type: `String`  (also be " Amount(₹))
    - Example: `"premium_w_tax": "12500"`(remove all , and remove ₹)
44. GST Percentage (compulsory filed (18 % , 4.50 % , 2.25 % , 1.80 % , 0 %)) 
    - Type: `String`  (if there is empty means based on premium_w_tax)
    
    - Example: `"policy_gst": "18 %"`(before "%" need space)give based on the amount of premium_w_tax and premium_wo_tax 
45. GST Amount  (Not None or not null)
    - Type: `String`  
    - Example: `"'gst_value": "1900"`
46. Total Premium Without Tax  
    - Type: `String`  
    - Example: `"premium_wo_tax": "10600"`
47. Annualised Net Premium  
    - Type: `String`  
    - Example: `"annualised_net_premium": "10600"`
48. Total Sum Assured      
    - Type: `String`  
    - Example: `"total_sum_insured": "1000000"`
---
### PAYMENT DETAILS
49. Type of Payment  (Should not be None)(must be in this mode_of_payment`: must be one of → `UPI Payment`, `NEFT`, `Card Payment`, `Financier`, `Online Payment`, `DD`, `EMI`, `Gpay`, `PhonePe`, `Cash`, `Cheque`.  )
    - Type: `String`must be in this (`UPI Payment`,`NEFT`,`Card Payment`,`Financier`,`Online Payment`,`DD`,`EMI`,`Financier`,`Gpay`,`PhonePe`,`Cash`,`Cheque`) 
    - Example: `"mode_of_payment": "NEFT"`
50. Bank Name  
    - Type: `String`  
    - Example: `"bank_name": "HDFC Bank"`
51. Branch Name  (only place first letter only capital)
        must be based on the Bank_IFSC_code (not shop name)(should not be none)
    - Type: `String`  branch_name give based on the Bank_IFSC_code (only place first letter only capital)

    - Example: `"branch_name": "HOSUR"`
52. Account Number  
53. IFSC Code  
54. Cheque Number  
55. Cheque Date  (DD-MM-YYYY)
56. Customer Name as per Bank  

---
### POLICY DETAILS
57. Application Number (for HDFC before PROPOSAL FORM/ELECTRONIC PROPOSAL be the  Application Number ) 
58. Policy Number  
    ---
### ADDITIONAL DETAILS
59. Policy Issued Date  
60. Policy Start Date  
61. Policy Expiry Date  
62. Policy Status  
---
### AGENCY DETAILS
63. Agency Name  
    only take "Agency_Name": "VIZZA INSURANCE BROKING SERVICES PRIVATE LIMITED" otherwise you give me  "Agency_Name":None 
64. Agency Code  

---
⚠️ Please return your **final response as a single, completed JSON object under `Generated json`**.
If any values are not found in the document, write them as:
"Field_Name": None
 {
    "insurance_company_name":None,
    "business_category":None,
    "insurance_branch_id":None,
    "addon_cover_status":None,
    "addon_cover_remarks":None,
    "plan_name":None,
    "subplan_name":None,
    "business_type":None,
    "proposer_name":None,
    "proposer_dob":None,
    "proposer_gender":None,
    "aadhar_no":None,
    "pancard_availabe":None,
    "pan_no":None,
    "proposer_height":None,
    "proposer_weight":None,
    "proposer_education":None,
    "proposer_email":None,
    "proposer_mobile":None,
    "proposer_mobile_alternate":None,
    "permanent_address":None,
    "communication_address":None,
    "state":None,
    "proposer_occupation":None,
    "office_name":None,
    "proposer_annual_income":None,
    "life_assured_name":None,
    "life_assured_dob":None,
    "life_assured_gender":None,
    "nominee_name":None,
    "nominee_dob":None,
    "nominee_relationship":None,
    "appointee_name":None,
    "appointee_dob":None,
    "appointee_relationship":None,
    "ppt":None,
    "pt":None,
    "premium_frequency":None,
    "no_of_due":None,
    "premium_w_tax":None,
    "policy_gst":None,
    "gst_value":None,
    "premium_wo_tax":None,
    "annualised_net_premium":None,
    "total_sum_insured":None,
    "mode_of_payment":None,
    "bank_name":None,
    "branch_name":None,
    "account_no":None,
    "ifsc_code":None,
    "cheque_number":None,
    "cheque_date":None,
    "customer_name":None,
    "application_no":None,
    "policy_no":None,
    "issuance_date":None,
    "policy_from_date":None,
    "policy_to_date":None,
    "policy_status":None,
    "Agency_Name":None,
    "Agency_Code":None
    
}
Use code with caution.
Json """


banks = [
    "UNION BANK",
    "CENTRAL BANK OF INDIA",
    "KERALA GRAMIN BANK",
    "BHAGINI NIVEDITA SAHAKARI BANK LTD PUNE",
    "UJJIVAN BANK",
    "LAXMI VILAS BANK",
    "THE KANGRA CENTRAL COOPERATIVE BANK LIMITED",
    "DEUSTCHE BANK",
    "PAYTM PAYMENTS BANK LTD",
    "UNION BANK OF INDIA",
    "CITY UNION BANK OF INDIA",
    "JANAKALYAN SAHAKARI BANK LIMITED",
    "THE NASIK MERCHANTS COOPERATIVE BANK LIMITED",
    "ORIENTAL BANK OF COMMERCE",
    "NEW INDIA COOPERATIVE BANK LIMITED",
    "VIJAYA BANK",
    "CORPORATION BANK",
    "FIRSTRAND BANK LIMITED",
    "THE SURATH PEOPLES COOPERATIVE BANK LIMITED",
    "AXIS BANK",
    "FIRST ABU DHABI BANK PJSC",
    "NATIONAL BANK FOR AGRICULTURE AND RURAL DEVELOPMENT",
    "SAMARTH SAHAKARI BANK LTD",
    "CAPITAL SMALL FINANCE BANK LIMITED",
    "BANK OF MAHARASHTRA",
    "EMIRATES NBD BANK P J S C",
    "CREDIT AGRICOLE CORPORATE AND INVESTMENT BANK CALYON BANK",
    "DEVELOPMENT BANK OF SINGAPORE",
    "IDBI BANK",
    "NKGSB COOPERATIVE BANK LIMITED",
    "CITY UNION BANK LIMITED",
    "THE KARAD URBAN COOPERATIVE BANK LIMITED",
    "AUSTRALIA AND NEW ZEALAND BANKING GROUP LIMITED",
    "INDUSIND BANK",
    "CITI BANK",
    "RAJARAMBAPU SAHAKARI BANK LIMITED",
    "SYNDICATE BANK",
    "VASAI VIKAS SAHAKARI BANK LIMITED",
    "PUNE URBAN CO OP",
    "SURGUJA KSHETRIYA GRAMIN BANK",
    "SBM BANK MAURITIUS LIMITED",
    "RAJGURUNAGAR SAHAKARI BANK LIMITED",
    "APNA SAHAKARI BANK LIMITED",
    "THE JALGAON PEOPELS COOPERATIVE BANK LIMITED",
    "NORTH EAST SMALL FINANCE BANK LIMITED",
    "ADITYA BIRLA IDEA PAYMENTS BANK",
    "KARUR VYSYA BANK",
    "WOORI BANK",
    "STATE BANK OF MYSORE",
    "THE NAINITAL BANK LIMITED",
    "UNITED OVERSEAS BANK LIMITED",
    "JAMMU AND KASHMIR BANK LIMITED",
    "FINO PAYMENTS BANK",
    "DENA BANK",
    "DOMBIVLI NAGARI SAHAKARI BANK LIMITED",
    "NAGPUR NAGARIK SAHAKARI BANK LIMITED",
    "JP MORGAN BANK",
    "INDIAN OVERSEAS BANK",
    "DHANALAKSHMI BANK",
    "FEDERAL BANK",
    "PARNER DIST SAINIK SAHKARI BANK",
    "KAVERI GRAMEENA BANK",
    "STATE BANK OF HYDERABAD",
    "BANK OF BARODA",
    "EXPORT IMPORT BANK OF INDIA",
    "BANK OF INDIA",
    "HIMATNAGAR NAGRIK SAHAKARI BANK LTD",
    "TJSB SAHAKARI BANK LIMITED",
    "JALGAON JANATA SAHAKARI BANK LIMITED",
    "PUNJAB AND SIND BANK",
    "BHARAT COOPERATIVE BANK MUMBAI LIMITED",
    "THE MEHSANA URBAN COOPERATIVE BANK",
    "CANARA BANK",
    "ABU DHABI COMMERCIAL BANK",
    "DEOGIRI NAGARI SAHAKARI BANK LTD AURANGABAD",
    "NAGAR URBAN CO OPERATIVE BANK",
    "ALLAHABAD BANK",
    "RESERVE BANK OF INDIA",
    "JANASEVA SAHAKARI BANK LIMITED",
    "IDUKKI DISTRICT CO OPERATIVE BANK LTD",
    "ICICI BANK LIMITED",
    "RESERVE BANK OF INDIA PAD",
    "ANDHRA PRADESH GRAMEENA VIKAS BANK",
    "VASAI JANATA SAHAKARI BANK LTD",
    "TUMKUR GRAIN MERCHANTS COOPERATIVE BANK LIMITED",
    "SHINHAN BANK",
    "B N P PARIBAS",
    "UNITED BANK OF INDIA",
    "RBL BANK LIMITED",
    "MUFG BANK LTD",
    "AMBARNATH JAIHIND COOP BANK LTD AMBARNATH",
    "SMALL INDUSTRIES DEVELOPMENT BANK OF INDIA",
    "THE AP MAHESH COOPERATIVE URBAN BANK LIMITED",
    "KOTAK MAHINDRA BANK LIMITED",
    "ANDHRA BANK",
    "DOHA BANK QSC",
    "KRUNG THAI BANK PCL",
    "SUMITOMO MITSUI BANKING CORPORATION",
    "EQUITAS SMALL FINANCE BANK LIMITED",
    "INDIAN BANK",
    "THE COSMOS CO OPERATIVE BANK LIMITED",
    "THE TAMIL NADU STATE APEX COOPERATIVE BANK",
    "HSBC BANK",
    "CHINATRUST COMMERCIAL BANK LIMITED",
    "SURYODAY SMALL FINANCE BANK LIMITED",
    "NUTAN NAGARIK SAHAKARI BANK LIMITED",
    "FINCARE SMALL FINANCE BANK LTD",
    "KERALA STATE CO-OPERATIVE BANK",
    "SBI",
    "SOCIETE GENERALE",
    "SUTEX COOPERATIVE BANK LIMITED",
    "RABOBANK INTERNATIONAL",
    "ANDHRA PRAGATHI GRAMEENA BANK",
    "KEB HANA BANK",
    "THE GADCHIROLI DISTRICT CENTRAL COOPERATIVE BANK LIMITED",
    "INDIA POST PAYMENT BANK",
    "INDUSTRIAL BANK OF KOREA",
    "DURGAPUR STEEL PEOPLES COOPERATIVE BANK LTD",
    "STATE BANK OF INDIA",
    "THE THANE BHARAT SAHAKARI BANK LIMITED",
    "PT BANK MAYBANK INDONESIA TBK",
    "THE RAJASTHAN STATE COOPERATIVE BANK LIMITED",
    "YES BANK",
    "TEXTILE TRADERS COOPERATIVE BANK LIMITED",
    "ALMORA URBAN COOPERATIVE BANK LIMITED",
    "MAHARASHTRA GRAMIN BANK",
    "THE MUMBAI DISTRICT CENTRAL COOPERATIVE BANK LIMITED",
    "PUNJAB AND MAHARSHTRA COOPERATIVE BANK",
    "HDFC BANK",
    "HARYANA STATE COOPERATIVE BANK",
    "THE NAVNIRMAN COOPERATIVE BANK LIMITED",
    "THE VARACHHA COOPERATIVE BANK LIMITED",
    "MAHARASHTRA STATE COOPERATIVE BANK",
    "SAHEBRAO DESHMUKH COOPERATIVE BANK LIMITED",
    "THE GREATER BOMBAY COOPERATIVE BANK LIMITED",
    "KODAGU DISTRICT COOPERATIVE CENTRAL BANK",
    "BANDHAN BANK LIMITED",
    "THE PANDHARPUR URBAN CO OP BANK LTD PANDHARPUR",
    "ESAF SMALL FINANCE BANK LIMITED",
    "JANATA SAHAKARI BANK LIMITED",
    "PUNJAB NATIONAL BANK",
    "THE KURMANCHAL NAGAR SAHAKARI BANK LIMITED",
    "SIR M VISVESVARAYA CO OPERATIVE BANK LTD",
    "AIRTEL PAYMENTS BANK LIMITED",
    "BASSEIN CATHOLIC COOPERATIVE BANK LIMITED",
    "IDFC BANK LIMITED",
    "IRINJALAKUDA TOWN COOPERATIVE BANK LTD",
    "THE HASTI COOP BANK LTD",
    "SHRI CHHATRAPATI RAJASHRI SHAHU URBAN COOPERATIVE BANK LIMITED",
    "BANK OF CEYLON",
    "AU SMALL FINANCE BANK LIMITED",
    "SBER BANK",
    "INDUSTRIAL AND COMMERCIAL BANK OF CHINA LIMITED",
    "THE ZOROASTRIAN COOPERATIVE BANK LIMITED",
    "ABHYUDAYA COOPERATIVE BANK LIMITED",
    "SARASWAT COOPERATIVE BANK LIMITED",
    "KARNATAKA GRAMIN BANK",
    "DEPOSIT INSURANCE AND CREDIT GUARANTEE CORPORATION",
    "THE WEST BENGAL STATE COOPERATIVE BANK",
    "PRAGATHI KRISHNA GRAMIN BANK",
    "JIO PAYMENTS BANK LIMITED",
    "CITIZEN CREDIT COOPERATIVE BANK LIMITED",
    "GS MAHANAGAR COOPERATIVE BANK LIMITED MUMBAI",
    "RAJKOT NAGRIK SAHAKARI BANK LIMITED",
    "KALYAN JANATA SAHAKARI BANK",
    "UJIVAN SMALL FINANCE BANK",
    "THE GUJARAT STATE COOPERATIVE BANK LIMITED",
    "DMK JAOLI BANK",
    "MIZUHO BANK LTD",
    "KALUPUR COMMERCIAL COOPERATIVE BANK",
    "KARNATAKA BANK LIMITED",
    "BANK OF AMERICA",
    "SOUTH INDIAN BANK",
    "JANA SMALL FINANCE BANK LTD",
    "THE SURAT DISTRICT COOPERATIVE BANK LIMITED",
    "DOHA BANK",
    "KALLAPPANNA AWADE ICHALKARANJI JANATA SAHAKARI BANK LIMITED",
    "IOB",
    "TJSB SAHAKARI BANK LTD",
    "AHMEDABAD MERCANTILE COOPERATIVE BANK",
    "G P PARSIK BANK",
    "THE KANGRA COOPERATIVE BANK LIMITED",
    "TEXTILE TRADERS CO OPERATIVE BANK LTD",
    "TELANGANA STATE COOP APEX BANK",
    "SOLAPUR JANATA SAHAKARI BANK LIMITED",
    "MASHREQBANK PSC",
    "HIMACHAL PRADESH STATE COOPERATIVE BANK LTD",
    "AKOLA JANATA COMMERCIAL COOPERATIVE BANK",
    "THE THANE DISTRICT CENTRAL COOPERATIVE BANK LIMITED",
    "THE SEVA VIKAS COOPERATIVE BANK LIMITED",
    "UCO BANK",
    "SURAT NATIONAL COOPERATIVE BANK LIMITED",
    "KARNATAKA BANK",
    "KOTAK MAHINDRA BANK",
    "THE MUNICIPAL COOPERATIVE BANK LIMITED",
    "CREDIT SUISEE AG",
    "DCB BANK LIMITED",
    "BARCLAYS BANK",
    "ZILA SAHAKRI BANK LIMITED GHAZIABAD",
    "THE VISHWESHWAR SAHAKARI BANK LIMITED",
    "THE SHAMRAO VITHAL COOPERATIVE BANK",
    "KARNATAKA VIKAS GRAMEENA BANK",
    "UTKARSH SMALL FINANCE BANK",
    "THE KARANATAKA STATE COOPERATIVE APEX BANK LIMITED",
    "THE BARAMATI SAHAKARI BANK LTD",
    "THE ANDHRA PRADESH STATE COOPERATIVE BANK LIMITED",
    "PNB",
    "STANDARD CHARTERED BANK",
    "KOZHIKODE DISTRICT COOPERATIAVE BANK LTD",
    "SHIKSHAK SAHAKARI BANK LIMITED",
    "PRIME COOPERATIVE BANK LIMITED",
    "THE BEGUSARAI CENTRAL CO OP",
    "RBL BANK LIMITED",
    "THE SINDHUDURG DISTRICT CENTRAL COOP BANK LTD",
    "CATHOLIC SYRIAN BANK LIMITED",
    "BANK OF MAHARASHTRA",
    "INDIAN BANK",
    "AHMEDNAGAR MERCHANTS COOP BANK LTD",
    "SHIVALIK MERCANTILE CO OPERATIVE BANK LTD",
    "TAMILNAD MERCANTILE BANK LIMITED",
    "WESTPAC BANKING CORPORATION",
    "PRATHAMA BANK",
    "JANASEVA SAHAKARI BANK BORIVLI LIMITED",
    "RESERVE BANK OF INDIA PAD",
    "THE AKOLA DISTRICT CENTRAL COOPERATIVE BANK",
    "THE KARUR VYSYA BANK LIMITED",
    "RBI PAD AHMEDABAD",
    "QATAR NATIONAL BANK SAQ",
    "THE DELHI STATE COOPERATIVE BANK LIMITED",
    "NATIONAL AUSTRALIA BANK LIMITED",
    "LAKSHMI VILAS BANK",
    "THRISSUR DISTRICT COOPERATIVE BANK LTD",
    "BANK OF BAHARAIN AND KUWAIT BSC",
    "THE BANK OF NOVA SCOTIA"
]

def find_bank(bank_name):
    if not bank_name:
        return None


    input_words = bank_name.lower().split()
    if len(input_words) < 2:
        return None

    input_prefix = ' '.join(input_words[:2])
    
    for bank in banks:
        bank_words = bank.lower().split()
        bank_prefix = ' '.join(bank_words[:2])
        
        if input_prefix == bank_prefix:
            return bank

    input_first_word = input_words[0]
    for bank in banks:
        bank_first_word = bank.lower().split()[0]
        if input_first_word == bank_first_word:
            return bank

    return None

def cleaning(data,text):
    if data.get("addon_cover_status")==None or data.get("addon_cover_status")=="null" or data.get ("addon_cover_status")=="no" or data.get("addon_cover_status")=="No":
        data["addon_cover_status"]="No"
    else:
        data["addon_cover_status"]="Yes"
    
    data["business_category"]="Life"

    data["business_type"]="fresh"
    if text and 'vizza' in text.lower():
        data['Agency_Name'] = "VIZZA INSURANCE BROKING SERVICES PVT LTD"
    elif data.get('Agency_Name', '') and 'vizza' in data.get('Agency_Name', '').lower():
        data['Agency_Code'] = data.get('Agency_Code')
    else:
        data['Agency_Code'] = None
        data["Agency_Name"] = None
        
    name=data["bank_name"]
    data["bank_name"]=find_bank(name)
    print(data["bank_name"])
    import re

    proposer_email = data.get("proposer_email")
    # print(proposer_email)
    # Simple regex for email validation
    email_regex = r"[^@]+@[^@]+\.[^@]+"

    if isinstance(proposer_email, str):
        # Masked or invalid placeholder
        if any(mask in proposer_email for mask in ["*", "xx", "XX"]):
            data["proposer_email"] = None
        # Not matching email pattern
        elif not re.match(email_regex, proposer_email.strip()):
            data["proposer_email"] = None
        # Valid email
        else:
            data["proposer_email"] = proposer_email.strip()
    else:
        data["proposer_email"] = None
    proposer_mobile = data.get("proposer_mobile")
    if isinstance(proposer_mobile, str) and any(mask in proposer_mobile for mask in ["*", "xx", "XX"]):
        data["proposer_mobile"] = None
    elif proposer_mobile in ("None", None, ""):
        data["proposer_mobile"] = None
    else:
        data["proposer_mobile"] = proposer_mobile

    pan_no = data.get("pan_no")
    if isinstance(pan_no, str) and any(mask in pan_no for mask in ["*", "xx", "XX"]):
        data["pan_no"] = None
    else:
        data["pan_no"] = pan_no

    # set pancard availability
    data["pancard_availabe"] = "No" if data.get("pan_no") is None else "Yes"
        
    data["business_category"]="Life"
    data["business_type"]="fresh"
        
    return data   

def life_background_processing(data):
    if data["url"]=="demo":
        base_url="https://erpproject.blr1.cdn.digitaloceanspaces.com/uat/life_salessheet/"+data["file"]
    else:
        base_url="https://erpproject.blr1.cdn.digitaloceanspaces.com/live/life_salessheet/"+data["file"]
    import requests
    print(base_url)
    file_name=data["file"]
    try:
        response = requests.get(base_url)
        pdf_content = response.content
        text = extract_text_from_pdf1(pdf_content)
        # print(text)
        output = None
        for attempt in range(5):
            try:
                output =gemini_result(text, system_prompt, user_prompt)
                break
            except Exception as e:
                wait = (2 ** attempt) + random.random()
                time.sleep(wait)
        if not output:
            return Response({"error": "Gemini model unavailable"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
      
      
        if isinstance(output, tuple):
            output = output[0]   # take the string part

        if not isinstance(output, str):
            raise TypeError(f"Unexpected gemini_result type: {type(output)}")

        a = output.replace("`", "").replace("json", "")
        
        print(f"Raw input for JSON parsing:{a}")
        data1=a
        lines = data1.strip().splitlines()
        result = {}


        for line in lines:
            if ":" in line:
                try:
                    key_part, value_part = line.split(":", 1)
                    key = key_part.strip().strip('",{}')
                    value = value_part.strip().strip('",{}')
                    if value.lower() == "null" or value.lower()=="none":
                        value = None
                    elif value.isdigit():
                        value = str((value))
                    result[key] = value
                except Exception as e:
                    print(f"Error processing line: {line} | {e}")
        # print(result)
        cleaned = cleaning(result,text) 
        cleaned["file"]=file_name
        return Response(cleaned)
    except Exception as e:
        print(f"Unexpected error: {e}")
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)