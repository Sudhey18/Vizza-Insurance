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
import os
from dotenv import load_dotenv

load_dotenv()  # Only needed if using .env files during local dev
API_KEYS = os.getenv("GOOGLE_API_KEYS", "").split(",")
# MODELS = ["models/gemini-1.5-flash","models/gemini-1.5-flash-8b","models/gemini-1.5-flash-002"]  
MODELS = [
    "models/gemini-2.5-pro-preview-03-25",
    "models/gemini-2.5-flash-preview-05-20",
    "models/gemini-2.5-flash",
    "models/gemini-2.5-flash-lite-preview-06-17",
    "models/gemini-2.5-pro-preview-05-06",
    "models/gemini-2.5-pro-preview-06-05",
    "models/gemini-2.5-pro",
    "models/gemini-2.0-flash-exp",
    "models/gemini-2.0-flash",
    "models/gemini-2.0-flash-001",
    "models/gemini-2.0-flash-lite-001",
    "models/gemini-2.0-flash-lite",
    "models/gemini-2.0-flash-lite-preview",
    "models/gemini-2.0-pro-exp",
    "models/gemini-2.0-pro-exp-02-05"
]

MODEL_CONFIG = {
    "temperature": 0.0,        
    "top_p": 1.0,             
    "top_k": 40,               
    "max_output_tokens": 50000, 
}

current_api_key = random.choice(API_KEYS)
genai.configure(api_key=current_api_key)   


import mimetypes
import time
import random

def get_mime_type(file_name):
    mime_type, _ = mimetypes.guess_type(file_name)
    return mime_type or "application/octet-stream"

def upload_file_to_gemini(file_content, file_name, model_name=None):
    """Uploads an image or PDF to Gemini and returns full raw text (OCR)."""
    fallback_models = [
        "models/gemini-2.5-flash",
        "models/gemini-2.5-flash-lite-preview-06-17"
    ]
    selected_model = model_name if model_name else random.choice(fallback_models)
    mime_type = get_mime_type(file_name)
    attempt = 0
    max_retries = 3

    while attempt < max_retries:
        try:
            print(f"🚀 Using OCR model: {selected_model} for {file_name} ({mime_type})")

            model = genai.GenerativeModel(
                model_name=selected_model,
                generation_config=MODEL_CONFIG
            )

            prompt = (
                "You are a top-tier OCR engine. Extract every word from the uploaded document. "
                "Do not summarize. Preserve line breaks and all visible text exactly. "
                "Return plain text, no explanation, no formatting."
            )

            response = model.generate_content(
                contents=[
                    prompt,
                    {"mime_type": mime_type, "data": file_content}
                ]
            )

            # Check for text output
            if hasattr(response, "text") and response.text:
                return str(response.text).strip()

            # Fallback check for parts
            if hasattr(response, "candidates"):
                candidates = response.candidates
                if candidates:
                    content = getattr(candidates[0], "content", None)
                    parts = getattr(content, "parts", []) if content else []
                    if parts and hasattr(parts[0], "text"):
                        return str(parts[0].text).strip()

            return "⚠️ OCR failed: No valid content returned."

        except Exception as e:
            error_msg = str(e)
            print(f"⚠️ OCR attempt {attempt + 1} failed: {error_msg}")

            if "429" in error_msg or "quota" in error_msg.lower():
                remaining_models = [m for m in fallback_models if m != selected_model]
                if remaining_models:
                    selected_model = random.choice(remaining_models)
                time.sleep(2)
            elif "400" in error_msg and "no pages" in error_msg.lower():
                return "⚠️ OCR failed: Image or document is unreadable or empty."
            else:
                return f"⚠️ OCR failed: {error_msg}"

        attempt += 1

    return f"⚠️ OCR failed after {max_retries} retries for file: {file_name}"


total_tokens_used = 0
def gemini_result(text, system_prompt, user_prompt, model_name=None, retries=5, initial_delay=5):
    global total_tokens_used
    import random
    import time

    selected_model = model_name if model_name else random.choices(
        [
            "models/gemini-2.5-pro",
            "models/gemini-2.5-flash",
            "models/gemini-2.0-flash",
            "models/gemini-2.0-pro-exp"
        ],
        weights=[0.6, 0.25, 0.1, 0.05]
    )[0]

    print(f"🚀 Using model: {selected_model}")
    delay = initial_delay
    attempt = 0

    while attempt < retries:
        try:
            model = genai.GenerativeModel(model_name=selected_model, generation_config=MODEL_CONFIG)
            response = model.generate_content(f"{system_prompt}\n\n{text}\n\n{user_prompt}")

            # print("📦 Gemini raw response:", response)

            # ✅ Track token usage
            if hasattr(response, "token_usage"):
                total_tokens_used += response.token_usage.total_tokens
            elif hasattr(response, "usage"):
                total_tokens_used += response.usage.total_tokens

            # ✅ Safely access text
            if hasattr(response, "text") and response.text:
                return response.text.strip()

            # ✅ Fallback: Try parts inside first candidate
            if hasattr(response, "candidates") and response.candidates:
                candidate = response.candidates[0]
                parts = getattr(candidate.content, "parts", []) if hasattr(candidate, "content") else []
                for part in parts:
                    if hasattr(part, "text"):
                        return part.text.strip()

            # ❌ No valid content
            finish_reason = getattr(response.candidates[0], "finish_reason", "unknown") if hasattr(response, "candidates") else "N/A"
            print("⚠️ Gemini responded with no usable text.")
            return f"🚨 Request failed: Gemini returned no content (finish_reason: {finish_reason})"

        except Exception as e:
            error_msg = str(e)
            print(f"⚠️ Attempt {attempt + 1} failed: {error_msg}")

            if "429" in error_msg:
                print("⏳ Rate limit hit. Retrying...")
                remaining_models = [m for m in MODELS if m != selected_model]
                if remaining_models:
                    selected_model = random.choice(remaining_models)
                time.sleep(delay)
                delay *= 2  # Optional: exponential backoff
            else:
                print("🛑 Non-rate-limit error occurred. Aborting.")
                return f"🚨 Request failed: {error_msg}"

        attempt += 1

    return "🚨 All attempts failed due to repeated rate limits or empty responses."



def extract_text_from_pdf1(pdf_content):
    import fitz  # PyMuPDF
    import PyPDF2
    import pdfplumber
    from io import BytesIO
    import re

    """Extract text from a PDF content using pdfplumber, PyPDF2, and PyMuPDF, and combine the results."""
    combined_text = ""
    combined_text2 = ""
    
    if isinstance(pdf_content, str):
        try:
            with open(pdf_content, 'rb') as f:
                pdf_content = f.read()  
        except Exception as e:
            return f"Unable to read the PDF file: {str(e)}"  

    pdf_stream = BytesIO(pdf_content)
    print(pdf_stream)
    text_pdfplumber = ""
    try:  
        with pdfplumber.open(pdf_stream) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                text_pdfplumber += page_text
    except Exception as e:
        print(f"PDFPlumber error: {str(e)}")
          
    text_pypdf2 = ""
    try:
        pdf_stream.seek(0)  
        reader = PyPDF2.PdfReader(pdf_stream)
        for page in reader.pages:
            page_text = page.extract_text() or ""
            text_pypdf2 += page_text
    except Exception as e:
        print(f"PyPDF2 error: {str(e)}")

    # ✅ Get OCR text (now guaranteed to be string)
    text = upload_file_to_gemini(pdf_content, data["file"])

    combined_text2 = upload_pdf_to_gemini(pdf_content)
    print(combined_text2)
    combined_text = text_pdfplumber.strip() + text_pypdf2.strip() + text_pdfplumber.strip() + combined_text2.strip()
    combined_text = combined_text.replace('\n', ' ')
    combined_text = combined_text.replace('\r\n', ' ')
    combined_text = combined_text.replace('\r', ' ')  
    return combined_text

system_prompt = """You are an expert insurance analyst.
Your role is to accurately extract and fill policyholder, nominee, premium, payment, and policy details from a provided insurance policy document. Your output must strictly follow a pre-defined JSON template named `Generated json`.
Special care must be taken to follow detailed instructions when interpreting vehicle-related fields (e.g., `Type_of_Vehicle`, `Commercial_Vehicle_Type`, `PCCV_Vehicle`) — apply refined classification logic only if those fields are present.

All date format should be in this format DD-MM-YYYY
-Bank branch name should full in that text 
-Bank_Branch_Name and Bank_name give based on the Bank_IFSC_code
-Bank_Branch_Name give based on the Bank_IFSC_code



"Field_Name": None
{

    # Payment Details

    "bank_name":None,
    "branch_name":None,
    "account_no":None,
    "ifsc_code":None,
    "chq_number":None,
    "cheque_date":None,
    "customer_name":None,
  
}
"""

user_prompt = """
Please answer the following questions from the insurance policy document. Each question includes the expected data type and a sample of how the extracted value should appear in the final JSON output.
Return your output strictly as a completed JSON object in the format titled `Generated json`. If a value is not found in the document, return it as `None` (without quotes).
---
### PAYMENT DETAILS
1. Bank Name  
    - Type: `String`  
    - Example: `"bank_name": "HDFC Bank"`
2. Branch Name  
        must be based on the Bank_IFSC_code (not shop name)
    - Type: `String`  Bank_Branch_Name give based on the Bank_IFSC_code
    - Example: `"branch_name": ""`
3. Account Number  
    - Type: `String`  
    - Example: `"account_no": "XXXXXXXX1234"`
4. IFSC Code  
    - Type: `String`  
    - Example: `"ifsc_code": "HDFC0001234"`
5. Cheque Number  
    - Type: `String` or `None`  
    - Example: `"chq_number": "000123"`
6. Cheque Date  (DD-MM-YYYY)
    - Type: `Date` or `None`  
    - Example: `"cheque_date": "20-05-2025"`
7. Customer Name as per Bank  
    - Type: `String`  
    - Example: `"customer_name": "RAHUL SHARMA"`
---
⚠️ Please return your **final response as a single, completed JSON object under `Generated json`**.
If any values are not found in the document, write them as:
"Field_Name": None
 {
    # Payment Details
    "bank_name":None,
    "branch_name":None,
    "account_no":None,
    "ifsc_code":None,
    "chq_number":None,
    "cheque_date":None,
    "customer_name":None,
}
Json """

def background_processing(data):
    if data["type"] == "Life_bank":
        if data["url"] == "demo":
            base_url = "https://erpproject.blr1.cdn.digitaloceanspaces.com/uat/life_salessheet/" + data["file"]
        else:
            base_url = "https://erpproject.blr1.cdn.digitaloceanspaces.com/live/life_salessheet/" + data["file"]
    elif data["type"] == "Health_bank":
        if data["url"] == "demo":
            base_url = "https://erpproject.blr1.digitaloceanspaces.com/uat/health_salessheet/" + data["file"]
        else: 
            base_url = "https://erpproject.blr1.digitaloceanspaces.com/live/health_salessheet/" + data["file"]
    
    print(base_url)
    
    try:
        response = requests.get(base_url)
        pdf_content = response.content
        # print(pdf_content)
        text = upload_file_to_gemini(pdf_content, data["file"])
        print("PDF text extraction done")
        
        output = gemini_result(text, system_prompt, user_prompt)
        
        # ✅ FIXED: Check if output is a dictionary or error string
        if isinstance(output, dict):
            return Response({"error": "AI processing failed", "details": output}, 
                          status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        # ✅ Check if it's an error message string
        if output.startswith("🚨"):
            return Response({"error": "AI processing failed", "message": output}, 
                          status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        # ✅ Now safe to use string methods
        a = output.replace("`", "").replace("json", "")
        print(f"Raw input for JSON parsing: {a}")
        
        # Parse the cleaned output
        lines = a.strip().splitlines()
        result = {}

        for line in lines:
            if ":" in line:
                try:
                    key_part, value_part = line.split(":", 1)
                    key = key_part.strip().strip('",{}')
                    value = value_part.strip().strip('",{}')
                    if value.lower() == "null" or value.lower() == "none":
                        value = None
                    elif value.isdigit():
                        value = str(value)
                    result[key] = value
                except Exception as e:
                    print(f"Error processing line: {line} | {e}")
        
        print("Final result:", result)
        return Response(result)
        
    except requests.exceptions.RequestException as e:
        print(f"Request error: {e}")
        return Response({"error": "Failed to download PDF", "details": str(e)}, 
                      status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    except Exception as e:
        
        print(f"Unexpected error: {e}")
        traceback.print_exc()
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)