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
    
# ]
import os
from dotenv import load_dotenv

load_dotenv()  # Only needed if using .env files during local dev

API_KEYS = os.getenv("GOOGLE_API_KEYS", "").split(",")
# MODELS = ["models/gemini-1.5-flash","models/gemini-1.5-flash-8b","models/gemini-1.5-flash-002"]  
# MODELS = ["models/gemini-2.5-pro","models/gemini-2.5-pro-preview-06-05","models/gemini-2.0-pro-exp", "models/gemini-2.5-flash-lite-preview-06-17"]

MODELS = [
    "models/gemini-2.5-pro-preview-03-25",
    "models/gemini-2.5-flash-preview-05-20",
    "models/gemini-2.5-flash-lite-preview-06-17",
    "models/gemini-2.5-pro-preview-05-06",
    "models/gemini-2.5-pro-preview-06-05",
    "models/gemini-2.5-pro",
    "models/gemini-2.0-flash-exp",
    "models/gemini-2.0-flash",    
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
    "max_output_tokens": 5000, 
}

current_api_key = random.choice(API_KEYS)
genai.configure(api_key=current_api_key)
# for model in genai.list_models():
#     # for model in client.models.list():
#     print(model.name, "-", model.version)
current_key_index = 0  # start from first key on app start
def rotate_api_key():
    """Rotate to the next API key in round-robin order (wrap-around)."""
    global current_api_key, current_key_index, API_KEYS

    if not API_KEYS:
        print("🚫 No API keys found!")
        return

    # ✅ Move to next index and wrap around if at the end
    current_key_index = (current_key_index + 1) % len(API_KEYS)
    current_api_key = API_KEYS[current_key_index]

    try:
        genai.configure(api_key=current_api_key)
        print(f"🔑 Rotated API key → Now using: {current_api_key[6:]}...")
    except Exception as e:
        print(f"⚠️ Failed to configure API key: {e}")
def upload_pdf_to_gemini(pdf_content, model_name=None):
    """Uploads a PDF (binary data) to Gemini and extracts text safely.
       Returns a string. Rotates API key/model on quota or rate-limit errors.
       Only processes the first 8 pages of the PDF.
    """
    tried_models = set()
    MODELS = [
        "models/gemini-2.5-pro-preview-03-25",
        "models/gemini-2.5-flash-preview-05-20",
        "models/gemini-2.5-flash-lite-preview-06-17",
        "models/gemini-2.5-pro-preview-05-06",
        "models/gemini-2.5-pro-preview-06-05",
        "models/gemini-2.5-pro"
    ]

    selected_model = model_name if model_name else random.choice(MODELS)
    delay = 2  # initial delay in seconds
    max_delay = 60  # maximum delay for exponential backoff

    # Only send the first 8 pages to Gemini
    pdf_chunk = get_first_n_pages(pdf_content, n=8)

    while True:
        tried_models.add(selected_model)
        print(f"🚀 Using OCR model: {selected_model} | 🔑 API key index: {current_key_index} ({current_api_key[6:]}...)")

        model = genai.GenerativeModel(
            model_name=selected_model,
            generation_config=MODEL_CONFIG
        )

        try:
            response = model.generate_content(
                contents=[
                    "You are an advanced OCR system. Extract the full text from this PDF **without summarizing**. "
                    "Ensure all text, including policy schedules, tables, and details from the first 8 pages only. "
                    "Preserve line breaks, paragraphs, and lists. Return as a plain string, not in dict, list, or tuple.",
                    {"mime_type": "application/pdf", "data": pdf_chunk}
                ]
            )
            print("📥 Raw response preview:", str(getattr(response, "text", "")[:1000]))

            # --- Fallback-first parsing: candidates -> parts -> text ---
            candidates = getattr(response, "candidates", [])
            if candidates:
                content = getattr(candidates[0], "content", None)
                parts = getattr(content, "parts", []) if content else []
                combined_text = ""
                if isinstance(parts, list) and parts:
                    for part in parts:
                        if isinstance(part, dict) and "text" in part:
                            combined_text += part["text"].strip()
                        elif hasattr(part, "text"):
                            combined_text += str(part.text).strip()
                        elif isinstance(part, str):
                            combined_text += part.strip()
                    if combined_text:
                        return combined_text

            # --- Safe fallback: use response.text if no candidates ---
            primary_text = getattr(response, "text", None)
            if primary_text:
                return primary_text.strip()

            print("⚠️ No valid text extracted from response.")
            return "⚠️ OCR failed: No valid content returned."

        except Exception as e:
            error_msg = str(e)
            print(f"⚠️ OCR failed with {selected_model}: {error_msg}")

            # Handle rate-limit / quota errors
            if "429" in error_msg or "quota" in error_msg.lower() or "ResourceExhausted" in error_msg:
                print("🔄 Quota/Rate limit hit. Switching model/API key...")
                rotate_api_key()
                remaining_models = [m for m in MODELS if m != selected_model]
                if not remaining_models:
                    print("🛑 All models failed or rate-limited.")
                    return "🚨 All attempts failed due to repeated rate limits or errors."
                selected_model = random.choice(remaining_models)
                print(f"🔄 Retrying with different model: {selected_model}")
                time.sleep(delay)
                delay = min(delay * 2, max_delay)  # exponential backoff

            # Handle other known retryable errors
            elif "invalid operation" in error_msg.lower():
                rotate_api_key()
                remaining_models = [m for m in MODELS if m != selected_model]
                if not remaining_models:
                    print("🛑 All models failed or rate-limited.")
                    return "🚨 All attempts failed due to repeated rate limits or errors."
                selected_model = random.choice(remaining_models)
                print(f"🔄 Retrying with different model: {selected_model}")
                time.sleep(delay)
                delay = min(delay * 2, max_delay)

            else:
                return f"⚠️ OCR failed: {error_msg}"

total_tokens_used = 0
LAST_GEN_MODEL = None
import random
import time
import random
import time

def gemini_output(text, system_prompt, user_prompt, model_name=None, initial_delay=5):
    global total_tokens_used,LAST_GEN_MODEL
    remaining_models=[]

    MODELS = [
        "models/gemini-2.5-pro",
        "models/gemini-2.5-flash-lite-preview-06-17",
        "models/gemini-2.0-flash",        
        "models/gemini-2.0-flash-lite",
        "models/gemini-2.0-flash-lite-001",
        "models/gemini-2.0-flash-lite-preview",
    ]

    # Pick initial model
    selected_model = model_name if model_name else random.choices(
        MODELS,
        weights=[0.5, 0.15, 0.15, 0.1, 0.1, 0.05]
    )[0]
    
    print(f"🚀 Using model: {selected_model}")
    print(f"🚀 Using model: {selected_model} | 🔑 API key index: {current_key_index} ({current_api_key[6:]}...)")
    delay = initial_delay
    # failed_models = set()

    while True:
        LAST_GEN_MODEL = selected_model
        try:
            model = genai.GenerativeModel(model_name=selected_model, generation_config=MODEL_CONFIG)
            response = model.generate_content(f"{system_prompt}\n\n{text}\n\n{user_prompt}")
            print(response)
            # Count tokens used
            if hasattr(response, "token_usage"):
                total_tokens_used += response.token_usage.total_tokens
            elif hasattr(response, "usage"):
                total_tokens_used += response.usage.total_tokens

            # Return valid text
            try:
                primary_text = getattr(response, "text", None)
                if primary_text:
                    return primary_text.strip(),selected_model
            except Exception:
                print("⚠️ No valid .text found in response. Falling back to candidate parts.")

            # ✅ Fallback: parse from candidates > content > parts
            candidates = getattr(response, "candidates", [])
            if candidates:
                content = getattr(candidates[0], "content", None)
                parts = getattr(content, "parts", []) if content else []

                if isinstance(parts, list) and parts:
                    for part in parts:
                        if isinstance(part, dict) and "text" in part:
                            return part["text"].strip(),selected_model
                        elif hasattr(part, "text"):
                            return str(part.text).strip(),selected_model
                        elif isinstance(part, str):
                            return part.strip(),selected_model

            print("⚠️ No valid text extracted from response.")
            return "⚠️ OCR failed: No valid content returned.",selected_model
            # if not candidates or not content or not parts:
            #     print("⚠️ No valid text extracted from response candidates/text/parts from {selected_model}. Switching Model..")
            #     remaining = [m for m in MODELS if m != selected_model]
            #     if not remaining:
            #         return("OCR failed: No valid content returned from any model.",selected_model)
            #     selected_model = random.choice(remaining)
            #     time.sleep(delay)
            #     delay = min(delay * 2, 60)  # exponential backoff with cap
            #     continue
            # print("⚠️ No valid text extracted from response.")
            # return "⚠️ OCR failed: No valid content returned.",selected_model

        except Exception as e:
            error_msg = str(e)
            # failed_models.add(selected_model)  # mark model as failed

            if "429" in error_msg:
                rotate_api_key()
                if(len(remaining_models)) == len(MODELS):
                    remaining_models.clear()
                # else:
                    # pass
                for m in MODELS:
                    if m != selected_model:   # ✅ equality check, not "in"
                        remaining_models.append(m)
                if not remaining_models:
                    print("🛑 All models failed or rate-limited.")
                    return "🚨 All attempts failed due to repeated rate limits or errors.",selected_model
                selected_model = random.choice(remaining_models)
                print(f"🔄 Retrying with different model: {selected_model}")
                time.sleep(delay)
                delay *= 2  # exponential backoff
            elif "Invalid operation" in error_msg.lower():
                rotate_api_key()
                if(len(remaining_models)) == len(MODELS):
                    remaining_models.clear()
                for m in MODELS:
                    if m != selected_model:   # ✅ equality check, not "in"
                        remaining_models.append(m)
                if not remaining_models:
                    print("🛑 All models failed or rate-limited.")
                    return "🚨 All attempts failed due to repeated rate limits or errors.",selected_model
                selected_model = random.choice(remaining_models)
                print(f"🔄 Retrying with different model: {selected_model}")
                time.sleep(delay)
                delay *= 2  # exponential backoff
            else:
                print("🛑 Non-rate-limit error occurred. Aborting.")
                print("Error details:", error_msg)
                return f"🚨 Request failed: {error_msg}",selected_model

def remove_parentheses_text(data):
    new_data = {}
    for key, value in data.items():
        if value:
            new_value = re.sub(r'\s*\([^)]*\)', '', value).strip()
            match = re.search(r'[\d,]+\.\d{2}(?:\s*[+\-*/]\s*[\d,]+\.\d{2})*\s*=\s*([\d,]+\.\d{2})', new_value)
            if match:
                new_value = match.group(1)
            if re.search(r'\b(?:eligible|not\s+applicable|not\s+provided|not\s+explicitly|not\s+specified|not\s+available|unclear|not\s+opted|not\s+mentioned)\b', new_value, re.IGNORECASE):
                new_value = ''
            elif re.search(r'\bNA\b', new_value, re.IGNORECASE):
                new_value = ''
            elif re.search(r'\bNaN\b', new_value, re.IGNORECASE):
                new_value = ''
            new_value = re.sub(r'\d+(\.\d{2})?\s*[\+\-]\s*\d+(\.\d{2})?\s*=\s*', '', new_value).strip()
            new_data[key] = new_value if new_value else None
        else:
            new_data[key] = None
    return new_data
 
def format_keys(data):
    field_mapping = {
        "Insurance_Company_Name": ["insurance_company","insurance_company_name_in_the_text","insurance_company_name","insurance_company_name_in_the_text(uppercase)"],
        "Policy_No": ["policy_number","policy_no","policy_number_with_special_character_only_get_policy_number_from_your_policy_details"],
        "Insurance_Company_Name":["Insurance_Branch_Name"],
        "Policy_Insurance_Date": ["policy_issue_date","date_&_signature_of_proposal/renewal_notice_(yyyy-mm-dd)","date_of_issue","policy_insurance_date_(yyyy-mm-dd)_specifically_for_royal_sundaram_general_insurance_company_limited","date_of_issue_(yyyy-mm-dd)","data_of_issue","date_&_signature_of_proposal/renewal_notice","Policy_Insurance_Date","policy_insurance_date_(yyyy-mm-dd)","policy_insurance_date_or_renewal_notice_date_(yyyy-mm-dd)","date_&_signature_of_proposal/renewal_notice_(yyyy-mm-dd)","policy_insurance_date_or_renewal_notice_date","policy_insurance_date","policy_insurance_date_or_renewal_notice_date","date_&_signature_of_proposal/renewal_notice"],
        "Risk_Start_Date": [
            "risk_start_date",
            "risk_start_date_or_period_of_policy_starts_date_from_or_period_of_insurance_from_date_or_policy_period_from_date_or_od_cover_period_valid_from_date_or_from_00",
            "period_of_insurance_start_date",
            "od_cover_period_valid_from"
        ],
        "Risk_End_Date": ["risk_end_date_or_period_of_policy_end_date_to_period_of_insurance_to_date_or_policy_period_date_to_or_od_cover_period_valid_till_date_or_to_midnight_of_date_or_period_of_insurance_end_date_(yyyy-mm-dd)",
            "risk_end_date","risk_end_date_or_period_of_policy_end_date_to_period_of_insurance_to_date_or_policy_period_date_to_or_od_cover_period_valid_till_date_or_to_midnight_of_date_or_period_of_insurance_end_date__(yyyy-mm-dd)",
            "risk_end_date_or_period_of_policy_end_date_to_period_of_insurance_to_date_or_policy_period_date_to_or_od_cover_period_valid_till_date_or_to_midnight_of_date_or_period_of_insurance_end_date",
            "od_cover_period_valid_till"
        ],
        "Policy_Status": ["policy_status"],
        "Customer_Name": ["customer_name"],
        "Address": ["customer_address", "customer_address_or_address"],
        "phone_no": ["phone_no",
            "customer_phone_number",
            "customer_phone_number_(if_this_characters_available_in_text_'*',_'xxx',_or_'xxx'_give_null)"
        ],
        "Email_id": ["email_id",
            "customer_email_address",
            "customer_email_id","email_address",
            "customer_email_address_(if_this_characters_available_in_text_'*',_'xxx',_or_'xxx'_give_null)"
        ],
        "Registration_No": ["registration_no","1-registration_number","2-registration_no.","3-registration_no","6-vehicle_registration_no.",
            "vehicle_no","vehicle_registration_no_(if_have_text_like_new_vehicle_or_new_or_new_vehicle_give_null)",
            "registration_mark","regn._Number", "Regn._number", "regn._number", 
            "registration_number","vehicle_registration_no1",
            "vehicle_registration_no",
            "vehicle_registration_no_(if_have_text_like_new_vehicle_or_new__or_new_vehicle_give_null)"
        ],
        "Seating_Capacity":["seating_capacity","seating_capacity_(including_driver)","carrying_capacity"],
        "Address":["address","customer_address_(full_address_including_street,_city,_state,_and_any_additional_address_lines)","customer_address","check_overall_text_to_get_give_customer_address_(full_address_including_street,_city,_state,_and_any_additional_address_lines)"],
        "Engine_No": ["engine_no"],
        "Chassis_No": ["chassis_no","chassis_no."],
        "Have_you_registered_your_vehicle": ["have_you_registered_your_vehicle","have_you_registered_your_vehicle?", "have_you_registered_your_vehicle_(based_on_vehicle_number_yes_or_no)",
            "have_you_registered_your_vehicle","Have_you_registered_your_vehicle",
            "have_you_registered_your_vehicle_(based_on_vehicle_number_yes_or_no)","have_you_registered_your_vehicle"
        ],
        "Year_of_Manufacture": ["year_of_manufacture","year_of_regn"],
        "GST_Other_TP": ["gst_on_other_liability_cover"],
        "GST_OD": ["gst_on_own_damage_section"],
        "GST_TP": ["gst_on_basic_liability_premium"],
        "CGST": ["total_cgst","CGST","CGST (9%)"],
        "SGST": ["total_sgst","SGST","SGST (9%)"],
        "IGST": ["total_igst"],

        "TP":["total_basic_liability_(add_all_this_discountforstatutorytppd,_bi-fuelkit(cng)@4%/inbuiltcngkit-endt,_passengerliabilitypremium,_basic_premium_including_premium_for_tppd_(amount))"
            ,"total_basic_liability(add_all_this_discountforstatutorytppd,.bi-fuelkit(cng)@4%/inbuiltcngkit-endt,_passengerliabilitypremium,basic_premium_including_premium_for_tppd_(amount))",
            "total_basic_liability_(add_all_this_discountforstatutorytppd,_bi-fuelkit(cng)@4%/inbuiltcngkit-endt.imt-25,_passengerliabilitypremium,_basic_premium_including_premium_for_tppd_(amount))"
            ,"total_basic_liability(add_all_this_discountforstatutorytppd,.bi-fuelkit(cng)@4%/inbuiltcngkit-endt.imt-25","basic_premium_including_premium_for_tppd_(amount))","total_basic_liability(add_all_this_discountforstatutorytppd,.bi-fuelkit(cng)@4%/inbuiltcngkit-endt.imt-25,_passengerliabilitypremium","basic_premium_including_premium_for_tppd_(amount))","total_basic_liability",
              "total_basic_liability(add_all_this_discountforstatutorytppd,.bi-fuelkit(cng)@4%/inbuiltcngkit-endt.imt-25,_passengerliabilitypremium,basic_premium_including_premium_for_tppd_(amount))"],
        "TP_passenger": ["passenger_liability_premium_(amount)","passenger_liability_premium_(check_in_tp_not_in_pa)","passenger_liability_premium"],
        "Basic_tppd": ["for_basic_liability_premium_(add_cng_/_lpg_kit_tp)s","basic_premium_including_premium_for_tppd_(amount)","basic_premium_including_premium_for_tppd"],
        "Tppd_Discount": ["discount_for_statutory_tppd_(amount)"],
        "TP_fuel_amount": ["bi-fuel_kit_(cng)_at_4%_or_inbuilt_cng_kit_-_endt.","bi_fuel_kit_(cng)_at_4%_or_inbuilt_cng_kit_-_endt._(amount)","bi-fuel_kit_(cng)_at_4%_or_inbuilt_cng_kit_-_endt._imt-25_(amount)","bi-fuel_kit_(cng)_at_4%_or_inbuilt_cng_kit_-_endt.__(amount)"],
        "Month_of_Manufacture": ["month_of_manufacture","month_of_manufacture"],
        "Age_of_Vehicle": ["age_of_vehicle"],
        "Type_of_Vehicle": ["type_of_vehicle"],
        "EV_Y/N": ["EV_YN","ev_y/n","ev_y_n","e_vehicle?","ev?","e_vehicle_or_it_is_electronic_vehicle?(based_on_vehicle_make_and_model)(only_yes_or_no)",
            "it_is_electronic_vehicle?","is_it_electronic_vehicle?","e_vehicle_or_it_is_electronic_vehicle?",
            "e_vehicle","is_electronic_vehicle?","iselectronicvehicle",
            "e_vehicle_or_it_is_electronic_vehicle?(based_on_vehicle_make_and_model)(only_yes_or_no)",
            "it_is_electronic_vehicle?(only_yes_or_no)_if_it_is_yes_,_combine_ev_in_type_of_vehicle_,_if_no_(add_one_in_type_of_vehicle)",
            "it_is_electronic_vehicle?(only_yes_or_no)",
            "e_vehicle_or_it_is_electronic_vehicle?","is_electronic_vehicle",
            "e_vehicle_or_it_is_electronic_vehicle?(based_on_vehicle_make_and_model)",
            "it_is_electronic_vehicle?_if_it_is_yes_,_combine_ev_in_type_of_vehicle_,_if_no_(add_one_in_type_of_vehicle)"
        ],
        "gvw_value":["gvw_value"],
        "PCCV_Vehicle":["pccv_vehicle"],
        "Type_of_body":["type_of_body","type_of_body_for_miscellaneous"],
        "Commercial_Vehicle_Type":["commercial_vehicle_type"],
        "CC": ["cc","cc/kw_or_cubic_capacity","cc", "cc/kw", "cubic_capacity","cubic_capacity_/_kilo_watt_/_gross_vehicle_weight_/_horsepower"],
        "Make": ["make_of_vehicle(iffco)","make","for__model_what_will_be_the_make_which_was_in_the_given_list_or_make","for_model_what_will_be_the_make_which_was_in_the_given_list_or_make"],
        "Model": ["model","vehicle_name(iffco)"],
        "Fuel_Type": ["fuel_type","fuel_type(based_on_vehicle_make_and_model)","fuel_type_(based_on_vehicle_make_and_model) "],
        "Sub_Fuel_Type": ["sub_fuel_type","pccv_fuel_type", "pccv_fuel_type_or_sub_fuel_type","pccv_fuel_type_or_sub_fuel_type_(based_on_vehicle_make_and_model)"],
        
        "CPA1":["CPA",
    "cpa_or_compulsory_personal_accident_(cpa)add_(personal_accident_cover)",
    "cpa","pa_owner_driver_csi_rs_1500000(amount)", 
    "pa_owner_driver", "Unnamed_PA_Cover", "Unnamed_PA_Cover_Personal_Accident_Cover",
    "cpa_or_compulsory_personal_accident_(cpa)add_(personal_accident_cover)_without_adding_legal_liability_(amount)",
    "cpa_or_pa_cover_for_owner_driver_in__premium_details_(not_sub-total)(amount)",
],  
"CPA":["CPA","cpa"],
 
        "Two_Wheeler_Category":["two-wheeler_category","two_wheeler_category"],
      
        "Add_On_covers":["add_on_covers","total_add_on_premium_(c)","total_add\xadon_cover_premium_(b)",'total_add\xadon_cover_premium_(b)(liberty)','ADD-ON COVERS PREMIUM'],
        "NCB": ["ncb_discount_amount(go_digit)_put_if_it_is_negative","ncb_(%)","bonus_discount_is_ncb","ncb_discount_amount(go_digit)","ncb_(%)(if_percent_is_give_means_it_as_ncb_value)","ncb_or_no_claim_bonus_(without_percentage_only_value)","ncb","no_claim_bonus", "ncb_or_no_claim_bonus", "ncb_or_no_claim_bonus_(without_percentage_only_value_)","no_claim_bonus_(20%)"],
        "Basic_OD_Premium": ["basic_od_premium", "basic_od_premium_or_total_basic_owm_damage_premium"],
        "Total_OD_Premium": ["total_od_premium","total_own_damage_premium(a)(universal)","total_od_premium","gross_od(a)","total_own_damage_premium_(a)_(magma)","total_own_damage_premium_(a)_or_total_(a)","total_own_damage_premium_(a)or_total(a)","total_own_damage_premium_(subtract_if_having_experience_based_discount)","total_owm_damage_premium_(subtract_if_having_experience_based_discount)","total_own_damage_premium_(a)","total_owm_damage_premium", "total_owm_damage_premium(subtract_if_having_experience_based_discount)","Total_Own_Damage_Premium","TOTAL PREMIUM (A)"],
        "Basic_TP_Premium": ["legal_liability_cover","basic_liability_premium","basic_tp_premium", "basic_tp_premium_or_basic_liability_premium", "basic_tp_premium_or_basic_premium_including_premium_for_tppd"],
        "Total_TP_Premium": ["कु_ल/total__िविधक_दाियतव_legal_liability_(amount)","कु_ल/total__िविधक_दाियतव_legal_liability","total_liability_premium_(b)-1","total_liability_premium_(b)","TOTAL PREMIUM (B)","tp_premium_or_total_liability_premium","total_tp_premium","total_tp_premium_(amount)","कु_ल/total_tp_premium_(amount)","tp_premium_or_total_liability_premium_extraction","(b)_total_liability_premium","tp_premium","total_legal_liability_premium_or_total_liability_premium_(b)","total_liability_premium_or_total_liability_premium","tp_premium_or_total_liability_premium","total_liability_premium_or_total_liability_premium", "total_liability_premium","total_liability_premium_(b)","Gross TP(B)"],
        "NET_Premium": ["net_premium",'what_is_the_net_premium_?',"total_premium_(sec_i)(reliance)",'net_premium_in_rs(amount)',"net_premium_(rs)(amount)","net_premium_in_rs(amount)","total_package_premium_(sec_i_+_ii_+_iii)","पीिमयम_premium","total_consideration_or_total_(a+b+c+d+e)","net_premium_or_total_consideration_or_net_premium_(b)","net_premium_or_total_consideration","net_premium", "net_premium_or_net_liability_premium","net_premium_or_net_liability_premium_or_gross_od_&_tp","TOTAL CONSIDERATION"],
        "GST_Amount1": ["total_gst_amount_(like_igst,_cgst,_sgst,_other_liability_cover)","total_gst_amount_(like_igst,cgst,sgst,other_liability_cover)","total_gst_amount","total_gst_amount(like_igst,cgst,sgst,other_liability_cover)","gst_amount","GST_Amount","GST_Amount1","total_gst_amount(like_igst,cgst,sgst)"],
        "Total": ["total(rounded_off)(united)","total", "total_or_total_premium_or_total_premium","total_premium","amount_collected","final_premium","total_premium_collected","TOTAL AMOUNT Rs.","AMOUNT COLLECTED"],
        "RTO_location": ["rto_location"],
        "RTO_state": ["rto_state","rto_state_first_two_letters_for_number_plate","rto_state_first_two_letters"],
        "RTO_location_city": ["rto_location_city","RTO_location","what_is_the_rto_location_city?","registration_authority","registration_authority_is_the_rto_location_city_for_royal_company_(based_on_address)","what_is_registration_authority","what_is_registration_authorit"],
        "RTO_city_code": ["based_on_the_rto_location_city_give_the_number_plate_code_(remove_space)",
            "based_on_the_rto_location_city_give_the_number_plate_code","number_plate_code",
            "based_on_the_rto_location_city_give_the_number_plate_code(remove_space)","based_on_the_rto_location_city_give_the_number_plate_code_(remove_space"
        ],
        "Vehicle_Number":["vehicle_number","what_is_the_registration_number_and_vehicle_number?","what_is_the_registration_number","what_is_the_registration_no.","what_is_the_registration_no","what_is_the_registration_mark","what_is_the_registration_mark_&_no.","what_is_the_vehicle_registration_no.","what_is_the_पंजी._संखया_regn._number","what_is_the_regi istration_mark_&_place","what_is_the_registrationnumber"],
        "PA_Driver":["pa_cover_for_owner_-_driver_under_section_iii_csi","pa_cover_for_owner_-_driver_under_section_iii_(csi)","pa_cover_for_owner_-_driver_under_section_iii_(csi)_rs.15,00,000.00*","pa_cover_for_owner_-_driver_under_section_iii_csi_rs.1,500,000"],
        "all_tp":["add_legal_liability_(paid_driver/cleaner,_coolies,_commercial/private_purpose)","add_legal_liability_(to_paid_driver_,_to_paid_employees_,for_any_other_extra,paid_driver/cleaner,_coolies,_commercial/private_purpose)",
            "add_legal_liability_(to_paid_driver),_to_paid_employees,_for_any_other_extra,paid_driver/cleaner,_coolies,_commercial/private_purpose)"
            ,"add_legal_liability_(to_paid_driver,_to_paid_employees,_for_any_other_extra,_paid_driver/cleaner,_coolies,_commercial/private_purpose)"
            ,"add_legal_liability_(to_paid_driver,_to_paid_employees,_for_any_other_extra,paid_driver/cleaner,_coolies,_commercial/private_purpose)"],
        "Two_Package_Category_Type":["two_package_category_type","package_type","package_type_or_package_category(should_have_standalone_od,standalone_tp,bundled,comprehensive_package)"],
        "Car_Package_Category_Type":["car_package_category_type","package_type","package_type_or_package_category(should_have_standalone_od,standalone_tp,bundled,comprehensive_package)"],
        "Commercial_Package_Category_Type":["commercial_package_category_type","package_type","package_type_or_package_category(should_have_standalone_od,standalone_tp,bundled,comprehensive_package)"],
        "Vizza_code": ["agent_license_code-1","partner_code_or_agency_code_or_intermediary_code_or_broker_code_or_intermediary_code_or_agent_license_code_or_business_source","partner_code_or_agency_code_or_intermediary_code_or_broker_code,_intermediary_code_or_agent_license_code_or_business_source","agent_license_code","partner_code_or_agency_code_or_intermediary_code_or_broker_code,_intermediary_code_or_agent_license_code","partner_code_or_agency_code_or_intermediary_code_or_broker_code,_intermediary_code","partner_code_or_agency_code_or_intermediary_code_or_broker_code","partner_code","Code"],
        "Vizza_name": ["agent_name","partner_name_or_agency_name_or_intermediary_name_or_broker_name_or_agent_name","partner_name_or_agency_name_or_intermediary_name_or_broker_name_or_agent_name","partner_name","partner_name_or_agency_name_or_intermediary_name_or_broker_name","Intermediary_Name"],
        "model_used":["model_used"]
    }
    for key, value in field_mapping.items():
        if isinstance(value, str) and ',' in value:
            if key != "Address":
                
                data[key] = value.replace(",", "")



    formatted_data = {}
    
    for key, value in data.items():
        target_key = key
        
        for mapped_key, possible_keys in field_mapping.items():
            if key in possible_keys:
                
                target_key = mapped_key
                
                break

        if target_key in formatted_data:
            if formatted_data[target_key] is None and value is not None:
                formatted_data[target_key] = value.replace(':', '').strip() if isinstance(value, str) else value
        else:
            formatted_data[target_key] = value.replace(':', '').strip() if isinstance(value, str) else value


    if formatted_data.get("EV_Y/N") in ["yes", "Yes","Y"]:
        if "EV" not in formatted_data.get("Type_of_Vehicle", ""):
            formatted_data["Type_of_Vehicle"] += " EV"

    return formatted_data


def standardize_registration_no(reg_no):
    if reg_no:
        reg_no = re.sub(r'[^A-Za-z0-9]', '', reg_no)  
        patterns = [
            r'^([A-Z]{2})(\d{2})([A-Z]{2})(\d{4})$',
            r'^([A-Z]{2})(\d{2})([A-Z])(\d{4})$',  
            r'^([A-Z]{2})-(\d{2})-(\w{1})-(\d{4})$',
            r'^([A-Z]{2})(\d{2})([A-Z])(\d{4})$', 
            r'^([A-Z]{2})-(\d{2})-([A-Z])-([\d]{4})$',
        ]
        for pattern in patterns:
            match = re.match(pattern, reg_no)
            if match:
                return ''.join(match.groups())
    return reg_no  


def format_date(date_str):
    if date_str is None:
        return None 
    
    date_str = re.sub(r'\b\d{2}:\d{2} hrs\b', '', date_str, flags=re.IGNORECASE).strip()
    date_str = re.sub(r'\bMidnight\b', '00:00', date_str, flags=re.IGNORECASE).strip()
    date_str = re.sub(r'\b(hours?|minutes?|seconds?|Hrs|hrs)\b', '', date_str, flags=re.IGNORECASE).strip()
    date_str = re.sub(r"(\d{1,2} \w{3}) '(\d{2})", r"\1 20\2", date_str)  
    date_str = re.sub(r'\b00\b', '', date_str).strip()  
    date_str = re.sub(r'\bPeriod of Insurance start date\b', '', date_str, flags=re.IGNORECASE).strip()
    date_str = re.sub(r'\bof date\b', '', date_str, flags=re.IGNORECASE).strip()  
    date_str = re.sub(r'\bor\b', '', date_str, flags=re.IGNORECASE).strip()  
    date_str = re.sub(r'\bfrom\b', '', date_str, flags=re.IGNORECASE).strip()  
    date_str = re.sub(r'\bto\b', '', date_str, flags=re.IGNORECASE).strip()  
    return date_str


def remove_currency_symbols(value):
    if not value:
        return None
    value = re.sub(r'\d+(\.\d{2})?\s*[\+\-]\s*\d+(\.\d{2})?\s*=\s*', '', value)
    return value.replace('\u20b9', '').replace(',', '').strip()

def extract_package_policy_type(text, vehicle_type):
 
    if vehicle_type in ['Two Wheeler', 'Two Wheeler EV']:
        if ("TWO WHEELERS LIABILITY ONLY POLICY" in text or "LIABILITY ONLY POLICY" in text or "Two Wheeler Vehicles Liability Policy" in text or "Two Wheeler Policy - Liability only" in text):
            return "standlone_tp"
        if ("Bundled Auto Secure " in text or "Bundled Motor Policy"in text or "TWO WHEELER-1 YEAR OWN DAMAGE COVER BUNDLED WITH 5 YEARS LIABILITY COVER"in text):
            return "bundled"
        if ("Two Wheeler Policy-Stand-alone Own Damage" in text or "Stand-Alone Own Damage Two wheeler" in text or  "Digit Two-Wheeler Stand-alone Own Damage Policy" in text or "Standalone Own Damage Two Wheeler Policy" in text):
            return "standlone_od"
        if (
            "Two-Wheeler Package Policy" in text or 
            "Two Wheeler Comprehensive Policy" in text or 
            "Two Wheeler" in text or 
            "PACKAGE POLICY" in text or 
            "Package Policy" in text or 
            "Package" in text or 
            "POLICY PACKAGE" in text or 
            "COMPREHENSIVE PACKAGE" in text or 
            "Two-Wheeler Package" in text or "two-wheeler package" in text or 
            "two Wheeler Package Policy" in text or "TWO WHEELER" in text
        ):
            return "comprehensive_package"
        if (" Standalone" in text or
            "stand-alone own damage" in text or "Standalone Own Damage" in text or 
            "Stand-Alone Own Damage" in text  or "Own Damage Policy" in text or 
            "OWN DAMAGE POLICY" in text or "Stand Alone Own Damage" in text or 
            "standalone own damage" in text or "Standalone Own Damage" in text
        ):
            return "standlone_od"
        if (
            "bundled" in text or "Bundled" in text or "BUNDLED" in text or 
            "Bundled" in text or "BUNDLED" in text or "two - wheelers policy bundled" in text or 
            "Two - Wheelers Policy Bundled" in text or "TWO - WHEELERS POLICY BUNDLED" in text
        ):
            return "bundled"
        if ("Liability only" in text or "Liability Only" in text or "LIABILITY ONLY"  in text or
            "stand-alone liability" in text or "Standalone liability" in text or 
            "LIABILITY ONLY POLICY" in text or "Liability Only Policy" in text or 
            "STAND-ALONE LIABILITY" in text or "Stand Alone Liability" in text or 
            "standalone liability" in text or "stand-alone Liability" in text or "Two Wheeler Liability Only Policy" in text or "Two Wheeler Policy - Liability only" in text
        ):
            return "standlone_tp"
        if (" Standalone" in text or
            "stand-alone own damage" in text or "Standalone Own Damage" in text or 
            "Stand-Alone Own Damage" in text  or "Own Damage Policy" in text or 
            "OWN DAMAGE POLICY" in text or "Stand Alone Own Damage" in text or 
            "standalone own damage" in text or "Standalone Own Damage" in text
        ):
            return "standlone_od"
        
        
       
        
        if (
            "Two-Wheeler Package Policy" in text or 
            "Two Wheeler Comprehensive Policy" in text or 
            "Two Wheeler" in text or 
            "PACKAGE POLICY" in text or 
            "Package Policy" in text or 
            "Package" in text or 
            "POLICY PACKAGE" in text or 
            "COMPREHENSIVE PACKAGE" in text or 
            "Two-Wheeler Package" in text or "two-wheeler package" in text or 
            "two Wheeler Package Policy" in text or "TWO WHEELER" in text
        ):
            return "comprehensive_package"

def extract_package_policy_type1(text, vehicle_type,formatted_data_dict): 


        total_od_premium = formatted_data_dict.get("Total_OD_Premium")
        if "Motor Commercial Vehicle Package Policy" in text:
            return "package"
        if vehicle_type in ['Commercial', 'Commercial EV']:
            if total_od_premium == "0.00" or total_od_premium is None:
                return "tp"
            else:
                return "package"
        if ("LIABILITY ONLY POLICY" in text):
            return "tp"
        if (
            "package policy" in text or 
            "THAN 3 WHEELER PACKAGE POLICY" in text or 
            "Motor Commercial Vehicle Package Policy" in text or 
            "Package Policy" in text or 
            "Package Policy" in text or 
            "PACKAGE POLICY" in text or 
            "Package Policy" in text or 
            "POLICY PACKAGE" in text or 
            "Passenger Carrying Vehicles Package Policy" in text or 
            "MOTOR GOODS CARRYING VEHICLE" in text or 
            "motor goods carrying vehicle" in text
        )  :
            return "package"
        if ( "Liability Only Policy" in text or 
            "liability only policy" in text or 
            "LIABILITY ONLY POLICY" in text or 
            "Liability only policy" in text or 
            "Liability only" in text or 
            "LiabilityOnlyPolicy" in text or 
            "LiabilityOnly" in text or 
            "Auto Secure - Liability Only Policy" in text or 
            "standalonemotorthirdparty" in text or 
            "STANDALONEMOTORTHIRDPARTY" in text or 
            "standalone motor third party" in text or 
            "STANDALONE MOTOR THIRDPARTY" in text or 
            "STANDALONE MOTOR THIRD PARTY" in text or 
            "Standalone Motor Third Party" in text
        ) :
            return "tp"
        if formatted_data_dict.get("coverage")=="Package":
            return "package"
        if formatted_data_dict.get("coverage")=="Liability":
            return "tp"
       


def  extract_package_policy_type2(text, vehicle_type):
    if vehicle_type in ['Private Car', 'Private Car EV']:
        # print(vehicle_type)
        if ("Standalone Motor Own Damage Policy for Private car" in text or "Private Car Policy-Stand-alone Own Damage" in text or "STAND-ALONE OWN DAMAGE POLICY FOR PRIVATE CAR" in text or "STAND-ALONE MOTOR OWN DAMAGE POLICY - PRIVATE CAR" in text or "Stand-Alone Own Damage Private Car Insurance Policy" in text):
           return "standlone_od"
        if ("Digit Private Car Policy" in text):
            return "comprehensive_package"
        if ("Standalone Motor Third Party Insurance - Private Car" in text):
            return "tp"
        if ("PackagePolicy"in text or 
            "package policy" in text or 
            "Package Policy" in text or 
            "Package Policy" in text or 
            "COMPREHENSIVE POLICY" in text or 
            "comprehensive policy" in text or 
            "PACKAGE POLICY" in text or
            "PACKAGE" in text or
            "PRIVATE CAR PACKAGE POLICY" in text or
            "Private Car - Package" in text 
        ):
            return "comprehensive_package"
        if ("Standalone"in text or 
            "stand-alone own damage" in text or 
            "Standalone Own Damage" in text or 
            "Stand-Alone Own Damage" in text or
            "Own Damage Policy" in text  or
            "STANDALONE OWN DAMAGE(OD)-PRIVATE CAR POLICY" in text 
        
        ):
            return "standlone_od"
        if ("PackagePolicy"in text or 
            "package policy" in text or 
            "Package Policy" in text or 
            "Package Policy" in text or 
            "COMPREHENSIVE POLICY" in text or 
            "comprehensive policy" in text or 
            "PACKAGE POLICY" in text or
            "PACKAGE" in text or
            "PRIVATE CAR PACKAGE POLICY" in text or
            "Private Car - Package" in text 
        ):
            return "comprehensive_package"
        if (
            "stand-alone liability" in text or 
            "Zuno Private Car Liability Only" in text or 
            "Liability Only Policy" in text or 
            "Standalone liability" in text or 
            "LIABILITY ONLY POLICY" in text or 
            "Liability only" in text or 
            "standalone liability" in text or 
            " Standalone Motor Third Party Insurance" in text or 
            "Private Car - Liability Only" in text or 
            "STANDALONE MOTOR THIRD PARTY" in text or 
            "STANDALONE LIABILITY" in text or
            "Private Car Liability Policy" in text
        ):
            return "standlone_tp"
        if ("PackagePolicy"in text or 
            "package policy" in text or 
            "Package Policy" in text or 
            "Package Policy" in text or 
            "COMPREHENSIVE POLICY" in text or 
            "comprehensive policy" in text or 
            "PACKAGE POLICY" in text or
            "PACKAGE" in text or
            "PRIVATE CAR PACKAGE POLICY" in text or
            "Private Car - Package" in text 
        ):
            return "comprehensive_package"
      
        if (
            "bundled" in text or 
            "Bundled" in text or 
            "BUNDLED" in text or 
            "Bundled Motor Policy" in text or 
            "Bundled Motor Policy for Private Car - Enhanced Covers" in text
        ):
            return "bundled"

vehicle_types = [
    "AGRICULTURAL TRACTORS", "AMBULANCES", "ANGLE DOZERS", "ANTI MALARIAL VANS", "BREAKDOWN VEHICLES",
    "BULLDOZERS", "BULLGRADERS", "CINEMA FILM RECORDING AND PUBLICITY VANS", "CLARK TRACTOR ELEVATORS",
    "COMPRESSORS", "CRANES", "DELIVERY TRUCKS PEDESTRIAN CONTROLLED", "DISPENSARIES", "DRAGLINE EXCAVATORS",
    "DRILLING RIGS", "DUMPERS", "DUST CARTS", "WATER CARTS", "ROAD SWEEPER", "TOWER WAGONS USED FOR OVERHEAD MAINS SERVICE",
    "ELECTRIC TROLLEYS OR TRACTORS", "ELECTRIC DRIVEN GOODS VEHICLES", "EXCAVATORS", "FIRE BRIGADE AND SALVAGE CORPS VEHICLE",
    "FOOTPATH ROLLERS", "FORK LIFT TRUCKS", "GRABS", "GRITTING MACHINES", "HEARSES", "HORSE BOXES", "LAWN MOWERS",
    "LADDER CARRIER CARTS", "LEVELLERS", "LETOURNA DOZERS", "MECHANICAL NAVVIES", "SHOVELS", "MILITARY TEA VANS",
    "MILK VANS (INSULATED)", "MOBILE PLANT", "MOBILE SHOPS AND CANTEENS", "MOBILE SURGERIES AND DISPENSARIES",
    "OIL AND PETROL TRANSPORT VEHICLES", "PLANE LOADERS AND OTHER VEHICLES", "PRISON VANS", "REFRIGERATION/PRE-COOLING UNIT",
    "RIPPERS", "ROAD ROLLERS", "ROAD SCRAPPING", "SURFACING AND PRE-MIX LAYING EQUIPMENT", "ROAD SWEEPERS",
    "ROAD SPRINKLERS USED ALSO AS FIRE FIGHTING VEHICLES", "SCRAPERS", "SCIENTIFIC VANS", "SHEEP FOOT TAMPING ROLLER",
    "SHOVELS", "SITE CLEARING AND LEVELLING PLANT", "SPRAYING PLANT", "TANKERS", "TAR SPRAYERS (SELF PROPELLED)",
    "TIPPERS", "TOWER WAGONS", "TRACTION ENGINES TRACTORS", "TRIAL BUILDERS", "TREE DOZERS", "TROLLEYS AND GOODS CARRYING TRACTORS"
]

def find_vehicle_types(text):
    if isinstance(text, dict):
        text = " ".join(str(v) for v in text.values() if v)
    elif not isinstance(text, str):
        text = str(text)

    if "TRACTOR" in text.upper():
        return "AGRICULTURAL TRACTORS"
    for vehicle in vehicle_types:
        if vehicle.lower() in text.lower():
            return vehicle 
        
        
insurance_companies = [
    "TATA AIG GENERAL INSURANCE COMPANY LIMITED",
    "GO DIGIT GENERAL INSURANCE COMPANY LIMITED",
    "HDFC ERGO GENERAL INSURANCE COMPANY LIMITED",
    "BAJAJ ALLIANZ GENERAL INSURANCE COMPANY LIMITED",
    "CHOLAMANDALAM MS GENERAL INSURANCE COMPANY LIMITED",
    "ICICI LOMBARD GENERAL INSURANCE COMPANY LIMITED",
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
    "NAVI GENERAL INSURANCE COMPANY LIMITED",
    "ZUNO GENERAL INSURANCE COMPANY LIMITED",
    "IFFCO-TOKIO GENERAL INSURANCE COMPANY LIMITED",
    "IFFCO TOKIO GENERAL INSURANCE COMPANY LIMITED",
    "KOTAK MAHINDRA GENERAL INSURANCE COMPANY LIMITED",
    "LIBERTY GENERAL INSURANCE COMPANY LIMITED",
    "MAGMA HDI GENERAL INSURANCE COMPANY LIMITED",
    "ROYAL SUNDARAM GENERAL INSURANCE COMPANY LIMITED",
    "ZURICH KOTAK GENERAL INSURANCE COMPANY LIMITED",
    "GENERALI CENTRAL INSURANCE COMPANY LIMITED"
]
def find_insurance_company(insurance_company_name):
    if not insurance_company_name:
        return None

    input_words = insurance_company_name.lower().split()
    if len(input_words) < 2:
        return None

    input_prefix = ' '.join(input_words[:2])
    
    for company in insurance_companies:
        company_words = company.lower().split()
        company_prefix = ' '.join(company_words[:2])
        
        if input_prefix == company_prefix:
            return company

    input_first_word = input_words[0]
    for company in insurance_companies:
        company_first_word = company.lower().split()[0]
        if input_first_word == company_first_word:
            return company

    return None

import time

def process_text_with_retry(file_name, text, system_prompt, user_prompt, max_retries=15):
    """
    Process text with retry logic for missing insurance company name.
    """
    for attempt in range(max_retries):
        try:
            # Attempt to process the text
            output = process_text(file_name, text, system_prompt, user_prompt)

            # Get the insurance company name
            insurance_name = output.get("Insurance_Company_Name")

            # Check if it's a valid string and not empty
            if isinstance(insurance_name, str) and insurance_name.strip() and insurance_name.strip().upper() != "NONE":
                print(f"✅ Successfully extracted insurance company: {insurance_name}")
                return output
            else:
                print(f"⚠️ Attempt {attempt + 1}: Insurance company name missing or invalid → {insurance_name}")
                if attempt < max_retries - 1:
                    time.sleep(5)  # Retry delay
                    continue
                else:
                    print("❌ All attempts failed to extract insurance company name")
                    return output

        except Exception as e:
            print(f"❌ Error in attempt {attempt + 1}: {str(e)}")
            if attempt == max_retries - 1:
                raise e
            time.sleep(5)

    return output


def gemini_output_with_fallback(text, system_prompt, user_prompt, model_name=None, retries=15):
    """
    Enhanced gemini_output with model fallback for better extraction
    """
    # Try different models if insurance name extraction fails
    fallback_models =[
        "models/gemini-2.5-pro",
        "models/gemini-2.5-flash-lite-preview-06-17",
        "models/gemini-2.0-flash", 
        "models/gemini-2.0-flash-lite",
        "models/gemini-2.0-flash-lite-001",
        "models/gemini-2.0-flash-lite-preview"
    ]
    
    selected_model = model_name if model_name else fallback_models[0]
    
    for attempt, model in enumerate(fallback_models):
        try:
            print(f"🚀 Attempt {attempt + 1}: Using model {model}")
            
            result = gemini_output(text, system_prompt, user_prompt, model_name=model)
            
            # Quick check if result contains insurance company info
            if "insurance" in result.lower() or "company" in result.lower():
                return result
            else:
                print(f"⚠️ Model {model} didn't extract insurance info properly")
                continue
                
        except Exception as e:
            print(f"❌ Model {model} failed: {str(e)}")
            continue
    
    # If all models fail, return the last result
    return gemini_output(text, system_prompt, user_prompt, model_name=fallback_models[0])

def process_text(pdf_file,text, system_prompt, user_prompt):

    extracted_data = {}
    output,model_used = gemini_output(text, system_prompt, user_prompt)
    print(output)
    # print("TYPE OF OUTPUT:", type(output))
    cleaned_output = output.replace('** ', '')\
                           .replace("Here are the details extracted from the provided text:\n", "")\
                           .replace("**", "")
    cleaned_output1 = cleaned_output.replace(" : ", '": "').replace(": ", '": "').replace(" :", '": "')
    cleaned_output1 = cleaned_output1.replace('\\', '').replace('\"\"', '').replace('\"','').replace('/"','').strip().replace("/",'')
    lines = [line.strip() for line in cleaned_output1.split('\n') if line.strip()]

    data_dict = {}
    for line in lines:
        if ':' in line:  
            key, value = line.split(':', 1)
            key = key.strip().replace(' ', '_').lstrip('*_')
            value = value.strip().strip('"').rstrip(',')
            if value.lower() == "null" or value == '':
                data_dict[key] = None
            else:
                data_dict[key] = value
    # print("data",data_dict)
    global LAST_GEN_MODEL
    data_dict["model_used"] = LAST_GEN_MODEL 
    
    if 'policy_no' in data_dict:
        data_dict['policy_no'] = re.sub(r'^1000', '', str(data_dict['policy_no'])).strip()
        data_dict['policy_no']=data_dict['policy_no'].replace(":","")
    value_counts = {}
    keys_to_check = ['cc/kw_or_cubic_capacity', 'cc/kw', 'cc', 'cubic_capacity']
    for key in keys_to_check:
        value = data_dict.get(key)
        if value != 'null' and value is not None:
            value_counts[value] = value_counts.get(value, 0) + 1
    if value_counts:
        most_common_value = max(value_counts, key=value_counts.get)  
    else:
        most_common_value = None
    data_dict["cc/kw_or_cubic_capacity"]=most_common_value
    data_dict["cc"]=most_common_value
    data_dict["cc/kw"]=most_common_value
    data_dict["cubic_capacity"]=most_common_value

    
    

    if not data_dict.get("month_of_manufacture"):
        data_dict["month_of_manufacture"] = "1"
    formatted_data_dict = format_keys(data_dict)

    

    
    formatted_data_dict["Type_of_body"] = find_vehicle_types(text)
    def safe_float(value):
        """Convert value to float if possible, otherwise return 0."""
        try:
            return float(value)
        except (ValueError, TypeError):
            return 0

    keys_to_cpa = [
    "pa_cover_for_owner_-_driver_under_section_iii_(csi)",
    "cpa_or_pa_cover_for_owner_driver_in__premium_details_(not_sub-total)",
    "cpa_or_pa_only_owner_driver",
    "pa_owner_driver",
    "pa_owner_driver_csi_rs_1500000",
    "cpa_or_pa_cover_for_owner_driver_without_adding_legal_liability",
    "cpa_or_compulsory_personal_accident_(cpa)add_(personal_accident_cover)",
    "pa_owner_driver_csi_rs_1500000(amount)",
    "cpa","pa_cover_for_owner_driver(icici)",
    "pa_owner_driver",
    "cpa_or_compulsory_personal_accident_(cpa)add_(personal_accident_cover)_without_adding_legal_liability_(amount)",
    "cpa_or_pa_cover_for_owner_driver_in__premium_details_(not_sub-total)(amount)",
    "pa_cover_for_owner_-_driver_under_section_iii_csi_rs.1,500,000__without_adding_legal_liability_to_driver_(amount)",
    "under_section_iii_(owner_driver),_csi_rs.1,500,000_(amount)",
    "total_pa_benefits",
    "total_personal_accident_benefits","total_cpa_without_adding_legal_liability",
    "total_cpa_or_total_personal_accident_premium_add_(personal_accident_cover)_without_adding_legal_liability_(amount)",
    "cpa_without_adding_legal_liability(amount)",
    "add_total_pa","1_year(s)_compulsory_pa_cover_for_owner_driver(tata)","total_pa_premium",
    "total_pa_premium",
    "pa_owner_driver_-si_rs.1500000_tenure_1_year(s)(magama)",
    "(+)compulsory_pa_premium_for_owner_driver(amount)","rs.1,500,000_royal_get_near_by_value_which_is_cpa(amount)",
    "(+)compulsory_pa_premium_for_owner_driver(sum_insured_rs_1500000)(amount)","total_pa_premium",
    "(+)compulsory_pa_premium_for_owner_driver(sum_insured_rs_1500000)","compulsory_pa_to_owner-driver_rs._15_lacs",
    "pa_cover_for_owner_-_driver_under_section_iii_(csi)_rs.15,00,000.00*(amount)",
    "under_section_iii_(owner_driver),_csi_rs.1,500,000_for_royal_sundaram_not_be_1500000(amount)",
    "under_section_iii_(owner_driver),_csi_rs.1,500,000_(amount)","rs.1,500,000_royal_get_near_by_value_which_is_cpa(amount)"
]

    value_counts_cpa = {}
    def safe_float(value):
        try:
            return float(value)
        except (ValueError, TypeError):
            return 0.0
    for key in keys_to_cpa:
        value = data_dict.get(key)  
        if value not in ["1500000.00", "1500000", "1600000.00", "1600000",None]:
            value_counts_cpa[value] = value_counts_cpa.get(value, 0) + 1
    royal_company_cpa = None
    chola_company_cpa = None
    universa_company_cpa = None
    new_india_company_cpa = None
    iffco_company_cpa = None
    sbi_company_cpa=None
    magma_company_cpa=None
    tata_company_cpa=None
    icici_company_cpa=None
    zuno_company_cpa=None
    hdfc_company_cpa=None
    kotak_company_cpa=None
    reliance_company_cpa=None
    future_company_cpa=None
    bajaj_company_cpa=None
    oriental_company_cpa=None
    united_company_cpa=None
    
    go_digit_company_cpa=None
    sriram_company_cpa=None
    liberty_company_cpa=None
    if 375.00 in value_counts_cpa or "375.00" in value_counts_cpa or "375" in value_counts_cpa:
        royal_company_cpa = "375.00"
    elif 315.00 in value_counts_cpa  or "315.00" in value_counts_cpa or "315" in value_counts_cpa:
        royal_company_cpa = "315.00"      
    elif 430.00 in value_counts_cpa or "430.00" in value_counts_cpa or "430" in value_counts_cpa:
        royal_company_cpa = "430.00"
    elif 275.00 in value_counts_cpa  or "275.00" in value_counts_cpa or "275" in value_counts_cpa :
         royal_company_cpa = "275.00"     
    elif 250.00 in value_counts_cpa or   "250.00" in value_counts_cpa or "250" in value_counts_cpa:
        royal_company_cpa = "250.00"
    elif 415.00 in value_counts_cpa  or "415.00" in value_counts_cpa or "415" in value_counts_cpa:
        royal_company_cpa = "415.00"
    elif 475.00 in value_counts_cpa  or "475.00" in value_counts_cpa or "475" in value_counts_cpa:
        royal_company_cpa = "475.00"
            
        
            
            
            
    if 375.00 in value_counts_cpa or "375.00" in value_counts_cpa:
        reliance_company_cpa = "375.00"
    if 330.00 in value_counts_cpa or "330.00" in value_counts_cpa or 330.0 in value_counts_cpa or 330 in value_counts_cpa or "330" in value_counts_cpa:
        go_digit_company_cpa = "330.00"
    elif 375.00 in value_counts_cpa or "375.00" in value_counts_cpa or "375" in text or 375 in value_counts_cpa or "375" in value_counts_cpa:
        go_digit_company_cpa = "375.00"
    elif 450.00 in value_counts_cpa or "450.00" in value_counts_cpa or 450.0 in value_counts_cpa or 450 in value_counts_cpa or "450" in value_counts_cpa:
        go_digit_company_cpa = "450.00"
    if 315.00 in value_counts_cpa or "315.00" in value_counts_cpa or "315" in text or 315 in value_counts_cpa or "315" in value_counts_cpa:
        sriram_company_cpa = "315.00"
    if 375.00 in value_counts_cpa  or  "375.00" in value_counts_cpa or 375.0 in value_counts_cpa or 375 in value_counts_cpa or "375" in value_counts_cpa:
        liberty_company_cpa = "375.00"

    if 425.00 in value_counts_cpa or "425.00" in value_counts_cpa or 425.0 in value_counts_cpa or 425 in value_counts_cpa or "425" in value_counts_cpa:
        chola_company_cpa = "425.00"
    elif 550.00 in value_counts_cpa or "550.00" in value_counts_cpa or 550.0 in value_counts_cpa or 550 in value_counts_cpa or "550" in value_counts_cpa:
        chola_company_cpa = "550.00"
    elif 750.00 in value_counts_cpa or "750.00" in value_counts_cpa or 750.0 in value_counts_cpa or 750 in value_counts_cpa or "750" in value_counts_cpa:
        chola_company_cpa = "750.00"
    elif 900.00 in value_counts_cpa or "900.00" in value_counts_cpa or 900.0 in value_counts_cpa or 900 in value_counts_cpa or "900" in value_counts_cpa:
        chola_company_cpa = "900.00"
    elif 500.00 in value_counts_cpa or "500.00" in value_counts_cpa or 500.0 in value_counts_cpa or 500 in value_counts_cpa or "500" in value_counts_cpa:
        chola_company_cpa = "500.00"
    elif 650.00 in value_counts_cpa or "650.00" in value_counts_cpa or 650.0 in value_counts_cpa or 650 in value_counts_cpa or "650" in value_counts_cpa:
        chola_company_cpa = "650.00"
    if 225.00 in value_counts_cpa or "225.00" in value_counts_cpa :
        universa_company_cpa = "225.00"
    elif 275.00 in value_counts_cpa or "275.00" in value_counts_cpa  or 275 in value_counts_cpa or "275" in value_counts_cpa:
        universa_company_cpa = "275.00"
    if 275.00 in value_counts_cpa or "275.00" in value_counts_cpa or 275 in value_counts_cpa or "275" in value_counts_cpa:
        new_india_company_cpa = "275.00"  
    elif 800.00 in value_counts_cpa  or "800.00" in value_counts_cpa or 800.0 in value_counts_cpa or 800 in value_counts_cpa or "800" in value_counts_cpa:
        new_india_company_cpa = "800.00"  
    if 330.00 in value_counts_cpa  or "330.00" in value_counts_cpa or 330.0 in value_counts_cpa or 330 in value_counts_cpa or "330" in value_counts_cpa:
        iffco_company_cpa = "330.00"  
    if 325.00 in value_counts_cpa or  "325.00" in value_counts_cpa or 325.0 in value_counts_cpa or 325 in value_counts_cpa or "325" in value_counts_cpa:
        sbi_company_cpa = "325.00"  
    if 450.00 in value_counts_cpa or  "450.00" in value_counts_cpa or 450.0 in value_counts_cpa or 450 in value_counts_cpa or "450" in value_counts_cpa:
        magma_company_cpa = "450.00"  
    if 375.00 in value_counts_cpa  or  "375.00" in value_counts_cpa or 375.0 in value_counts_cpa or 375 in value_counts_cpa or "375" in value_counts_cpa:
        tata_company_cpa = "375.00"  
    if 525.00 in value_counts_cpa   or  "525.00" in value_counts_cpa or 525.0 in value_counts_cpa or 525 in value_counts_cpa or "525" in value_counts_cpa:
        tata_company_cpa = "525.00"  
    if 599.00 in value_counts_cpa or "599.00" in value_counts_cpa or 599.0 in value_counts_cpa or 599 in value_counts_cpa or "599" in value_counts_cpa:
        icici_company_cpa = "599.00"  
    elif 675.00 in value_counts_cpa or "675.00" in value_counts_cpa or 675.0 in value_counts_cpa or 675 in value_counts_cpa or "675" in value_counts_cpa:
        icici_company_cpa = "675.00"  
    elif 475.00 in value_counts_cpa or "475.00" in value_counts_cpa or 475.0 in value_counts_cpa or 475 in value_counts_cpa or "475" in value_counts_cpa:
        icici_company_cpa = "475.00"  
    elif 350.00 in value_counts_cpa or "350.00" in value_counts_cpa or 350.0 in value_counts_cpa or 350 in value_counts_cpa or "350" in value_counts_cpa:
        icici_company_cpa = "350.00"  
        
    if 325.00 in value_counts_cpa  or "325.00" in value_counts_cpa or 325.0 in value_counts_cpa or 325 in value_counts_cpa or "325" in value_counts_cpa:
        hdfc_company_cpa="325.00"

    elif 375.00 in value_counts_cpa   or "375.00" in value_counts_cpa or 375.0 in value_counts_cpa or 375 in value_counts_cpa or "375" in value_counts_cpa or "375" in text:
        hdfc_company_cpa="375.00"
    
    if 220.00 in value_counts_cpa  or "220.00" in value_counts_cpa or 220.0 in value_counts_cpa or 220 in value_counts_cpa or "220" in value_counts_cpa or "220" in text:
        zuno_company_cpa="220.00"
    if 330.00 in value_counts_cpa  or "330.00" in value_counts_cpa or 330.0 in value_counts_cpa or 330 in value_counts_cpa or "330" in value_counts_cpa:
        kotak_company_cpa = "330.00"  
    if 330.00 in value_counts_cpa   or "330.00" in value_counts_cpa or 330.0 in value_counts_cpa or 330 in value_counts_cpa or "330" in value_counts_cpa:
        future_company_cpa = "330.00"  
    if 331.00 in value_counts_cpa   or "331.00" in value_counts_cpa or 331.0 in value_counts_cpa or 331 in value_counts_cpa or "331" in value_counts_cpa:
        bajaj_company_cpa = "331.00"  
    if 320.00 in value_counts_cpa   or "320.00" in value_counts_cpa or 320.0 in value_counts_cpa or 320 in value_counts_cpa or "320" in value_counts_cpa:
        oriental_company_cpa = "320.00"  
    elif 360.00 in value_counts_cpa   or "360.00" in value_counts_cpa or 360.0 in value_counts_cpa or 360 in value_counts_cpa or "360" in value_counts_cpa:
        oriental_company_cpa = "360.00"  
    if 275.00 in value_counts_cpa or  "275.00" in value_counts_cpa or 275.0 in value_counts_cpa or 275 in value_counts_cpa or "275" in value_counts_cpa:
        united_company_cpa = "275.00"  
    elif 325.00 in value_counts_cpa   or "325.00" in value_counts_cpa or 325.0 in value_counts_cpa or 325 in value_counts_cpa or "325" in value_counts_cpa:
        united_company_cpa = "325.00"  

    most_common_value_cpa = None  

    if value_counts_cpa:
        max_count = max(value_counts_cpa.values()) 
        if None in value_counts_cpa and value_counts_cpa[None] == max_count:
            most_common_value_cpa = None
        else:
            if max_count > 100000:
              
                most_common_value_cpa = min(value_counts_cpa, key=value_counts_cpa.get)
            else:
       
                most_common_value_cpa = max(value_counts_cpa, key=value_counts_cpa.get)

    if "Insurance_Company_Name" in formatted_data_dict:
       
        if formatted_data_dict["Insurance_Company_Name"] == "ROYAL SUNDARAM GENERAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = royal_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "BAJAJ ALLIANZ GENERAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = bajaj_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "MAGMA GENERAL INSURANCE LIMITED":
            most_common_value_cpa = magma_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "CHOLAMANDALAM MS GENERAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = chola_company_cpa   
        elif formatted_data_dict["Insurance_Company_Name"] == "UNIVERSAL SOMPO GENERAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = universa_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "THE NEW INDIA ASSURANCE COMPANY LIMITED":
            most_common_value_cpa = new_india_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "IFFCO TOKIO GENERAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = iffco_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "SBI GENERAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = sbi_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "MAGMA HDI GENERAL INSURANCE COMPANY LIMITED" or  formatted_data_dict["Insurance_Company_Name"] == "MAGMA GENERAL INSURANCE COMPANY LIMITED" :
            most_common_value_cpa = magma_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "TATA AIG GENERAL INSURANCE COMPANY LIMITED" or formatted_data_dict["Insurance_Company_Name"] == "TATA AIG GENERAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = tata_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "ICICI LOMBARD GENERAL INSURANCE COMPANY LIMITED" :
            most_common_value_cpa = icici_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "HDFC ERGO GENERAL INSURANCE COMPANY LIMITED" :
            most_common_value_cpa = hdfc_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "ZUNO GENERAL INSURANCE LIMITED" or formatted_data_dict["Insurance_Company_Name"]=="ZUNO GENERAL INSURANCE COMPANY LIMITED" :
            most_common_value_cpa = zuno_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "ZURICH KOTAK GENERAL INSURANCE COMPANY LIMITED" or formatted_data_dict["Insurance_Company_Name"]=="KOTAK MAHINDRA GENERAL INSURANCE COMPANY LIMITED" :
            most_common_value_cpa = kotak_company_cpa
            
        elif formatted_data_dict["Insurance_Company_Name"] == "RELIANCE GENERAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = reliance_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "GENERALI CENTRAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = future_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "THE ORIENTAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = oriental_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "UNITED INDIA INSURANCE COMPANY LIMITED":
            most_common_value_cpa = united_company_cpa
            
        elif formatted_data_dict["Insurance_Company_Name"] == "GO DIGIT GENERAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = go_digit_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "GO DIGIT GENERAL INSURANCE LIMITED":
            most_common_value_cpa = go_digit_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "SHRIRAM GENERAL INSURANCE COMPANY LIMITED":
            most_common_value_cpa = sriram_company_cpa
        elif formatted_data_dict["Insurance_Company_Name"] == "LIBERTY GENERAL INSURANCE COMPANY LIMITED" or formatted_data_dict["Insurance_Company_Name"]=="LIBERTY GENERAL INSURANCE LIMITED":
            most_common_value_cpa = liberty_company_cpa


    for key in keys_to_cpa:
        data_dict[key] = most_common_value_cpa
    formatted_data_dict["CPA"] = str(most_common_value_cpa)

    
    def safe_float(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.00

    def nullify_negative(value):
        try:
            value = float(value)
        except (ValueError, TypeError):
            return value
        return None if value < 0 else value

            
            
  
    insurer_name_raw = formatted_data_dict.get("Insurance_Company_Name", "")
    matched_insurer = find_insurance_company(insurer_name_raw)
    formatted_data_dict["Matched_Insurer"] = matched_insurer if matched_insurer else None


    formatted_data_dict["Insurance_Company_Name"]=formatted_data_dict["Matched_Insurer"] 
    if formatted_data_dict.get('Total_OD_Premium')==0.00 or  formatted_data_dict.get('Total_OD_Premium')==None:
        formatted_data_dict["NET_Premium"]=formatted_data_dict.get('Total_TP_Premium')

    if "CHOLAMANDALAM MS GENERAL INSURANCE COMPANY LIMITED" in formatted_data_dict.get("Insurance_Company_Name", "").upper():
        final_total = safe_float(formatted_data_dict.get("Total", 0))
        net_premium = safe_float(formatted_data_dict.get("NET_Premium", 0))
        if final_total > net_premium:
            gst_amount = final_total - net_premium
            formatted_data_dict["GST_Amount"] = str(gst_amount)
        else:
            formatted_data_dict["GST_Amount"] = formatted_data_dict.get("GST_Amount1")
    else:
        
        total = safe_float(formatted_data_dict.get("Total", 0))
    
        net_premium = safe_float(formatted_data_dict.get("NET_Premium"))
        gst_amount = 0.00
        if total != net_premium:
            gst_amount = total - net_premium
            if gst_amount == total or gst_amount == net_premium or net_premium == 0.00 or net_premium==None:
                fallback_net = safe_float(formatted_data_dict.get("Total_OD_Premium"))+ safe_float(formatted_data_dict.get("Total_TP_Premium"))
                if fallback_net:
                    formatted_data_dict["NET_Premium"] = fallback_net
                    net_premium = safe_float(formatted_data_dict.get("NET_Premium"))
                    gst_amount = total - net_premium
            gst_result = nullify_negative(gst_amount)
            formatted_data_dict["GST_Amount"] = str(gst_result) if gst_result is not None else formatted_data_dict.get("GST_Amount1")
            # formatted_data_dict["GST_Amount"] = str(nullify_negative(gst_amount))
        # print("What is the gst_amount ", formatted_data_dict["GST_Amount"])
        else:
            formatted_data_dict["GST_Amount"] =formatted_data_dict.get("GST_Amount1")
    if formatted_data_dict.get("GST_Amount")==formatted_data_dict.get("GST_Amount1"):
        
        formatted_data_dict["GST_Amount"] =formatted_data_dict.get("GST_Amount")
        # print("what is the gst amount : ",formatted_data_dict["GST_Amount"])
    else:
        formatted_data_dict["GST_Amount"] =formatted_data_dict.get("GST_Amount")
    if formatted_data_dict.get("Insurance_Company_Name"):
        formatted_data_dict["Insurance_Company_Name"] =formatted_data_dict.get("Insurance_Company_Name").replace("CO.","COMPANY")
    
    formatted_data_dict["model_used"] = data_dict["model_used"]
    # print(data_dict["model_used"])
    for key in ["Total_TP_Premium", "NET_Premium", "Basic_TP_Premium", "GST_Amount","CPA","Basic_OD_Premium","Total_OD_Premium","Add_On_covers","Total"]:
        value = formatted_data_dict.get(key, None)  
        if value == "None":
            formatted_data_dict[key] = None
        elif value is not None:
            try:
                formatted_data_dict[key] = "{:.2f}".format(round(float(str(value).replace(',', '')), 2))
            except ValueError:
                formatted_data_dict[key] = None





 
    type_of_vehicle = formatted_data_dict.get("Type_of_Vehicle")

    if type_of_vehicle == "Commercial Vehicle":
        formatted_data_dict["Type_of_Vehicle"] = "Commercial"

    

    if isinstance(text, tuple) or isinstance(text, list):
        text = " ".join(map(str, text))
    elif text is None:
        text = ""

    if text and 'vizza' in text.lower():
        formatted_data_dict['Vizza_name'] = "VIZZA INSURANCE BROKING SERVICES PVT LTD"
    elif formatted_data_dict.get('Vizza_name', '') and 'vizza' in formatted_data_dict.get('Vizza_name', '').lower():
        formatted_data_dict['Vizza_code'] = formatted_data_dict.get('Vizza_code')
    else:
        formatted_data_dict['Vizza_code'] = None
        formatted_data_dict["Vizza_name"] = None


    phone_no = formatted_data_dict.get('phone_no')
    if isinstance(phone_no, str) and ("*" in phone_no or "x" in phone_no or "X" in phone_no):
        formatted_data_dict['phone_no'] = None
    else:
        formatted_data_dict['phone_no'] = phone_no  
    email_id = formatted_data_dict.get('Email_id')
    if isinstance(email_id, str) and ("**" in email_id or "xx" in email_id or "XX" in email_id,"*" in email_id ):
        formatted_data_dict['Email_id'] = None
    elif email_id =="None":
        formatted_data_dict['Email_id'] = None
    elif email_id is not None and "*" in email_id:
        formatted_data_dict['Email_id'] = None
    else:
        formatted_data_dict['Email_id'] = email_id 
    
  

    if formatted_data_dict["CPA"]==None: 
        formatted_data_dict["CPA"]=formatted_data_dict.get("CPA1")
    school_name = ["correspondent", "managing director", "school", "chairman", "principal", "head master", "president"]
    stage_name = ["travel","TOURIST"]
    staff_name = ["bus"]
    seating_capacity = formatted_data_dict.get("Seating_Capacity")

    
    if seating_capacity is not None:
        try:
            seating_capacity = eval(seating_capacity)  
            if isinstance(seating_capacity, (int, float)):  


                if any(name in text.lower() for name in school_name) and seating_capacity > 6:
                    formatted_data_dict["PCCV_Vehicle"] = "school_bus"
                elif any(name in text.lower() for name in stage_name) and seating_capacity > 6:
                    formatted_data_dict["PCCV_Vehicle"] = "stage_bus"
                elif seating_capacity > 6:
                    formatted_data_dict["PCCV_Vehicle"] = "staff_bus"
                elif seating_capacity > 2 and  seating_capacity < 6:
                    formatted_data_dict["PCCV_Vehicle"] = "taxi"
                elif seating_capacity <= 2:
                    formatted_data_dict["PCCV_Vehicle"] = "bike"
                else:
                    formatted_data_dict["PCCV_Vehicle"] = formatted_data_dict["PCCV_Vehicle"]
            else:
                print("Error: seating_capacity is not a valid number.")
        except Exception as e:
            print(f"Error evaluating seating_capacity: {e}") 
    if formatted_data_dict.get("Insurance_Company_Name")=="CHOLAMANDALAM MS GENERAL INSURANCE COMPANY LIMITED":
        formatted_data_dict["Total_TP_Premium"]=str(safe_float(formatted_data_dict.get("Total_TP_Premium"))+safe_float(formatted_data_dict.get("CPA")))
        if formatted_data_dict.get("Add_On_covers") is None or formatted_data_dict.get("Add_On_covers") == 0.00:
            if data_dict.get("Total_(A)") is None:
                formatted_data_dict["Total_OD_Premium"] = formatted_data_dict.get("Total_OD_Premium")
            else:
               
                formatted_data_dict["Total_OD_Premium"] = formatted_data_dict.get("Total_OD_Premium")
           
        else:
            if data_dict.get("Total_(A)") is None:
                formatted_data_dict["Total_OD_Premium"] = formatted_data_dict.get("Total_OD_Premium")
            else:
                formatted_data_dict["Total_OD_Premium"] = formatted_data_dict.get("Total_OD_Premium")
                
            # formatted_data_dict["Total_TP_Premium"]=str(safe_float(formatted_data_dict.get("Total_TP_Premium"))+safe_float(formatted_data_dict.get("CPA")))
            # formatted_data_dict["Total_OD_Premium"]=str(safe_float(data_dict.get("Total(A)"))+safe_float(formatted_data_dict.get("Add_On_covers")))


    if formatted_data_dict.get("Insurance_Company_Name")=="GENERALI CENTRAL INSURANCE COMPANY LIMITED":
        if formatted_data_dict.get("GST_Amount") != data_dict.get("GST_Amount"):
            # formatted_data_dict["GST_Amount1"]=data_dict.get("GST_Amount")
            formatted_data_dict["GST_Amount"]=data_dict.get("GST_Amount")

    formatted_data_dict["Total_TP_Premium"] = str(safe_float(formatted_data_dict.get("NET_Premium")) - safe_float(formatted_data_dict.get("Total_OD_Premium")))
    
        # Calculate Basic_TP_Premium
    formatted_data_dict["Basic_TP_Premium"] = str(
        safe_float(formatted_data_dict.get("Total_TP_Premium", 0)) -
        safe_float(formatted_data_dict.get("CPA", 0)))
    
    if formatted_data_dict.get('Insurance_Company_Name') and "KOTAK" in formatted_data_dict["Insurance_Company_Name"]:
        formatted_data_dict["Insurance_Company_Name"]="KOTAK MAHINDRA GENERAL INSURANCE COMPANY LIMITED"
    
    from datetime import datetime


    current_datetime = datetime.now()
    formatted_data_dict["Uploaded_date"] = current_datetime.strftime("%Y-%m-%d")
    formatted_data_dict["Uploaded_time"] = current_datetime.strftime("%H:%M:%S")

    from datetime import datetime

    # Convert string to date helper
    def parse_date(date_str):
        for fmt in ("%Y-%m-%d", "%d%m%Y"):
            try:
                return datetime.strptime(date_str, fmt).date()
            except:
                continue
        return None

    # Set Policy_Insurance_Date if missing
    if not formatted_data_dict.get("Policy_Insurance_Date"):
        formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict["Uploaded_date"]

    formatted_data_dict["file_name"] = pdf_file

    # # Parse dates
    # current_date = parse_date(formatted_data_dict["Uploaded_date"])
    # policy_date = parse_date(formatted_data_dict.get("Policy_Insurance_Date"))

    # if policy_date and current_date and policy_date > current_date:
    #     other_dates = [
    #         parse_date(formatted_data_dict.get("policy_issue_Date")),
    #         parse_date(formatted_data_dict.get("Receipt_Date"))
    #     ]
        
    #     for date in other_dates:
    #         if date and date <= current_date:
    #             formatted_data_dict["Policy_Insurance_Date"] = date.strftime("%Y-%m-%d")
    #             break
    #     else:
    #         formatted_data_dict["Policy_Insurance_Date"] = current_date.strftime("%Y-%m-%d")
    # else:
    #     formatted_data_dict["Policy_Insurance_Date"] = policy_date.strftime("%Y-%m-%d") if policy_date else current_date.strftime("%Y-%m-%d")
   
    # print(data_dict)  
    key_order = [
        "Insurance_Company_Name",
        "Insurance_Branch_Name",
        "Policy_No",
        "Policy_Insurance_Date",
        "Risk_Start_Date",
        "Risk_End_Date",
        "Policy_Status",
        "Customer_Name",
        "Address",
        "phone_no",
        "Email_id",
        "State",
        "Have_you_registered_your_vehicle",
        "Registration_No",
        "Vehicle_Number",
        "RTO_location_city",
        "Engine_No",
        "Chassis_No",
        "Year_of_Manufacture",
        "Month_of_Manufacture",
        "Type_of_Vehicle",
        "EV_Y/N",
        "Age_of_Vehicle",
        "gvw_value",
        "Commercial_Vehicle_Type",
        "Type_of_body",
        "Car_Package_Category_Type",
        "Two_Package_Category_Type",
        "Commercial_Package_Category_Type",
        "PCCV_Vehicle",
        "CC",
        "Model",
        "Make",
        "Fuel_Type",
        "Sub_Fuel_Type",
        "Seating_Capacity",
        "Two_Wheeler_Category",
        "NCB",
        "Basic_OD_Premium",
        "Total_OD_Premium",
        "Add_On_covers",
        "Basic_TP_Premium",
        "CPA",
        "CPA1",
        "Total_TP_Premium",
        "GST_Amount",
        "GST_Amount1",
        "NET_Premium",
        "Total",
        "Vizza_code",
        "Vizza_name",
        "file_name",
        "Uploaded_date",
        "Uploaded_time",
        "model_used"
        
    ]

    formatted_data_dict = {
    key: formatted_data_dict[key].strip() if key in formatted_data_dict and isinstance(formatted_data_dict[key], str) else None
    for key in key_order
}   
    formatted_data_dict["Insurance_Branch_Name"]=data_dict.get("Insurance_Branch_Name")
    print(formatted_data_dict)
    return formatted_data_dict


def upload_pdf(request):
    """Render the PDF upload page."""
    return render(request, 'upload_pdf.html')

def success(request):
    """Render success page."""
    return render(request, 'success.html')

from django.conf import settings
import os
import json
import pandas as pd
import time 
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
from datetime import datetime, timedelta 
import os
import json
from openpyxl import Workbook
from openpyxl.styles import Font
import pandas as pd
import os
import boto3
import pandas as pd
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from datetime import datetime, timedelta
from botocore.exceptions import NoCredentialsError
SPACE_NAME = os.getenv("SPACE_NAME")
REGION = os.getenv("REGION")
ACCESS_KEY = os.getenv("ACCESS_KEY")
SECRET_KEY = os.getenv("SECRET_KEY")
ENDPOINT_URL = os.getenv("ENDPOINT_URL")
from django.conf import settings  # Assuming you're using Django settings



BATCH_SIZE = 5 # Process PDFs in batches of 10
DELAY_BETWEEN_FILES = 3 # 2-second delay between each file

def optimized_processing(pdf_files, process_pdf_task, base_url, person_code2, first_name, last_name, url1, system_prompt, user_prompt, filepath):
    results = []
    already_exit = []
    already_exit_1 = []
    comp_exit = []
    comp_exit1 = []
    not_extract = []
    not_extract1 = []
    no_code = []
    no_code1 = []
    success = []
    success1 = []
    vechile_exit = []
    vechile_exit1 = []
    Error = []
    Error1 = []
    unable_read = []
    unable_read1 = []
    invalid_pdf = []
    invalid_pdf1 = []
    mis_pdf = []
    mis_pdf1 = []
    policy_map = {}
    id_map = {}
  

    max_workers = min(8, os.cpu_count() * 2)
  # Optimized worker count

    output_folder = os.path.join(settings.MEDIA_ROOT, "motor_policy_files")
    os.makedirs(output_folder, exist_ok=True)
    
    
    output_filename = f"{len(pdf_files)}.xlsx"
    output_path = os.path.join(output_folder, output_filename)
    print()
    def process_file_with_retry(file_name, retries=17, initial_delay=3):
        """
        Process a single file with retries and exponential backoff.
        Handles rate limits, request errors, and transient failures.
        """
        delay = initial_delay
        for attempt in range(1, retries + 1):
            try:
                result = process_pdf_task(
                    file_name, base_url, person_code2, first_name, last_name,
                    url1, system_prompt, user_prompt, filepath
                )
                if result:  # Ensure result is valid
                    return result
                else:
                    raise ValueError("Empty result returned from process_pdf_task")
            except Exception as e:
                error_msg = str(e)
                # Retry on 429 or transient network/server errors
                if "429" in error_msg or isinstance(e, requests.exceptions.RequestException):
                    wait_time = delay + random.uniform(1, 5)  # Add jitter
                    print(f"⚠️ Retry {attempt}/{retries} for {file_name}. Waiting {wait_time:.2f}s due to error: {error_msg}")
                    time.sleep(wait_time)
                    delay = min(delay * 2, 300)  # exponential backoff
                    continue
                else:
                    # Non-retryable error → return immediately
                    return {"file_name": file_name, "status": "Failed", "error": error_msg}

        # After all retries fail
        return {
            "file_name": file_name,
            "status": "Failed",
            "error": f"🚨 Gave up after {retries} retries due to persistent errors."
        }


    from concurrent.futures import ThreadPoolExecutor, as_completed

    def process_files_in_batches(files):
        """
        Process PDF files in batches with delays between batches.
        Ensures no files are skipped, even if exceptions occur.
        """
        local_results = []
        print("TOTAL_FILES:", len(files))

        for i in range(0, len(files), BATCH_SIZE):
            batch = files[i:i + BATCH_SIZE]
            print(f"🔄 Processing batch {i // BATCH_SIZE + 1} ({len(batch)} files)...")

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_file = {
                    executor.submit(process_file_with_retry, file): file for file in batch
                }

                for future in tqdm(
                    as_completed(future_to_file),
                    total=len(batch),
                    desc=f"Batch {i // BATCH_SIZE + 1}",
                    unit="file"
                ):
                    file_name = future_to_file[future]
                    try:
                        result = future.result()
                        if not result:
                            result = {"file_name": file_name, "status": "Failed", "error": "No result returned"}
                        local_results.append(result)
                    except Exception as e:
                        local_results.append({"file_name": file_name, "status": "Failed", "error": str(e)})

            print(f"✅ Finished batch {i // BATCH_SIZE + 1}, processed {len(local_results)} files so far")
            time.sleep(DELAY_BETWEEN_FILES)  # Delay between batches

        return local_results




    results = process_files_in_batches(pdf_files)

    
    for result in results:
        file_name = result.get("file_name", "")
        response_text = result.get("response_text", "")
        try:
            if response_text and isinstance(response_text, str):
                status = json.loads(response_text).get("message", "")
            else:
                status = ""
        except json.JSONDecodeError as e:
            print(f"❌ Failed to decode JSON for file {file_name}: {e}")
            print(f"📦 response_text was: {repr(response_text)}")
            status = ""
        policy_no = result.get("Policy_no") or ""

        policy_no = policy_no.replace(" ", "").replace("-", "").replace("_", "")

        new_file_name = result.get("new_file_name", file_name)
        new_file_name = "_".join(file_name.split("_")[2:])
        if not isinstance(file_name, str):  
            file_name = "Unknown_File"

        if status == "Policy .No already exists!":
            already_exit_1.append(file_name)
            already_exit.append((file_name, status, policy_no))
            policy_map[file_name] = policy_no 

        elif status == "Insurance Company Not Authorized":
            comp_exit.append(file_name)
            comp_exit1.append((file_name, status, ""))
        elif status == "File Data Not Extracted ":
            not_extract.append(file_name)
            not_extract1.append((file_name, status, ""))
        elif status == "We cannot allow this policy. Please contact the MIS team":
            mis_pdf.append(file_name)
            mis_pdf1.append((file_name, status, ""))
            
        elif status == "Vehicle No already exists!":
            vechile_exit.append(file_name)
            vechile_exit1.append((file_name, status, policy_no))
            
        elif status == "Broking code missing":
            no_code.append(file_name)
            no_code1.append((file_name, status, ""))
        elif status == "Success" or status=="Motor Datasheet Added successfully!":
            success.append((file_name, status, policy_no))
            success1.append(file_name)
            policy_map[file_name] = policy_no 

        elif status == "The PDF file is invalid and cannot be processed.":
            invalid_pdf.append(file_name)
            invalid_pdf1.append((file_name, status, ""))
        elif status in ["Unable to read the PDF document.", "Unable To Read The Files"]:
            unable_read.append(file_name)
            unable_read1.append((file_name, status, ""))
        else:
            Error.append(file_name)
            Error1.append((file_name, status, ""))
    all_results = already_exit + comp_exit1 + not_extract1+vechile_exit1 + no_code1 + success + Error1 + unable_read1 + invalid_pdf1+mis_pdf1
    df = pd.DataFrame(all_results, columns=["File Name", "Status", "Policy No"])

    df["Employee Code"] = ""
    df["Partner Code"] = ""

    df_success1 = df[df["Status"] == "Success"].drop(columns=["File Name","Status"], errors="ignore")
    df_success = df[df["Status"] == "Success"]
    df_others = df[df["Status"] != "Success"]
    output_filename = f"{person_code2}_{len(pdf_files)}_{datetime.now().strftime('%Y%m%d%H%M%S')}.xlsx"
    excel_output_path = os.path.join(output_folder, output_filename)
    df_combined = pd.concat([df_success, df_others], ignore_index=True)
    with pd.ExcelWriter(excel_output_path, engine="openpyxl") as writer: 
        df_success1.to_excel(writer, index=False, sheet_name="Success")
        df_others.to_excel(writer, index=False, sheet_name="Other_response")
        df_combined.to_excel(writer, index=False, sheet_name="Combined")
        workbook = writer.book
        for sheet_name in ["Success", "Other_response", "Combined"]:
            worksheet = writer.sheets[sheet_name]
            for col in worksheet.iter_rows(min_row=1, max_row=1, values_only=False):
                for cell in col:
                    cell.font = Font(bold=True)
            for col_idx, col in enumerate(worksheet.columns, start=1):
                max_length = 0
                col_letter = get_column_letter(col_idx)  
                for cell in col:
                    try:
                        if cell.value:
                            max_length = max(max_length, len(str(cell.value)))
                    except:
                        pass
                adjusted_width = max_length + 2  
                worksheet.column_dimensions[col_letter].width = adjusted_width
    session = boto3.session.Session()
    client = session.client(
        "s3",
        region_name=REGION,
        endpoint_url=f"https://{REGION}.digitaloceanspaces.com",
        aws_access_key_id=ACCESS_KEY,
        aws_secret_access_key=SECRET_KEY
    )
    destination_path = f"{'uat' if url1 == 'demo' else 'live'}/motor_datasheet/ocr_excelurl/{output_filename}"
    print(f"Expected Path: {destination_path}")
    try:
        client.upload_file(excel_output_path, SPACE_NAME, destination_path, ExtraArgs={"ACL": "public-read"})
        file_url = f"https://{SPACE_NAME}.{REGION}.digitaloceanspaces.com/{destination_path}"
        print("File uploaded successfully:", file_url)
    except NoCredentialsError:
        print("Credentials not available.")
    except Exception as e:
        print("Error uploading file:", e)
    excel={}
    excel["person_code"]=person_code2
    excel["file_url"]=file_url
    json_payload = json.dumps(excel)
    if url1=="live":
        post_url = 'https://erp.tecdata.in/api/ocr/data-add-excel'
        headers = {'Content-Type': 'application/json'}
    elif url1=="demo":
        post_url = 'https://demo.tecdata.in/api/ocr/data-add-excel'
        headers = {'Content-Type': 'application/json'}
    post_response = requests.post(post_url, data=json_payload, headers=headers)
    overall_result = {
        "Total_Files": str(len(pdf_files)),
        "Total_Success": str(len(success)),
        "Already_Exits": str(len(already_exit)),
        "Not_Uploaded": str(sum(len(x) for x in [Error, comp_exit, not_extract, no_code, invalid_pdf, unable_read])),
        # "Motor Datasheet Added successfully!": success1,
        "Success": success1,
        "Policy .No already exists!": already_exit_1,
        "Vehicle No already exists!": vechile_exit,
        "Unable To Read The Files": Error,
        "Insurance Company Not Authorized": comp_exit,
        "File Data Not Extracted": not_extract,
        "Broking code missing": no_code,
        "The PDF file is invalid and cannot be processed.": invalid_pdf, 
        "Unable to read the PDF document.": unable_read,
        "File_path": file_url,
        "post_response": post_response
    }

    return overall_result
def pdf_to_images_pymupdf(pdf_file_content, output_folder):
    os.makedirs(output_folder, exist_ok=True)
    doc = fitz.open(stream=pdf_file_content, filetype="pdf")
    image_paths = []
    for i in range(len(doc)):
        page = doc.load_page(i)
        pix = page.get_pixmap()
        image_path = os.path.join(output_folder, f'output_page_{i + 1}.png')
        pix.save(image_path)
        image_paths.append(image_path)
    return image_paths 

from PyPDF2 import PdfReader, PdfWriter
from io import BytesIO

def get_first_n_pages(pdf_bytes, n=8):
    reader = PdfReader(BytesIO(pdf_bytes))
    writer = PdfWriter()
    for page in reader.pages[:n]:
        writer.add_page(page)
    chunk_bytes = BytesIO()
    writer.write(chunk_bytes)
    return chunk_bytes.getvalue()
model = genai.GenerativeModel("models/gemini-2.5-flash")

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
    with open(image_path, "rb") as img_file:
        img_data = img_file.read()

    response = model.generate_content(
        contents=[
            "You are an advanced OCR system. Extract and format the text from this image while preserving structure (line breaks, paragraphs, lists). If any text is unreadable, mark it as [unreadable].",
            {"mime_type": "image/png", "data": img_data}
        ]
    )

    extracted_text = response.text if response and response.text else "[No text extracted]"
    
    return extracted_text


def extract_text_from_pdf_gemini(pdf_content):
    combined_text = ""
    output_image_folder = "output_images/"
    image_paths = pdf_to_images_pymupdf(pdf_content, output_folder=output_image_folder)
    
    for image_path in image_paths:
        try:
            text = upload_image_to_gemini(image_path)
            combined_text += text + " "
        except Exception as e:
            print(f"Gemini OCR extraction failed for {image_path}: {e}")
        finally:
            if os.path.exists(image_path):
                os.remove(image_path)
    
    return combined_text
def extract_text_from_pdf1(pdf_content):
    import fitz  # PyMuPDF
    import PyPDF2
    import pdfplumber
    from io import BytesIO
    import re
    import os
    import sys
    import contextlib

    # Utility to suppress stderr (for fitz warnings)
    @contextlib.contextmanager
    def suppress_stderr():
        with open(os.devnull, 'w') as devnull:
            old_stderr = sys.stderr
            sys.stderr = devnull
            try:
                yield
            finally:
                sys.stderr = old_stderr

    """Extract text from a PDF content using pdfplumber, PyPDF2, and PyMuPDF, and combine the results."""
    combined_text = ""
    combined_text2 = ""
    # combined_text3 = ""
    # combined_text3 = upload_pdf_to_gemini(pdf_content)

    if isinstance(pdf_content, str):
        try:
            with open(pdf_content, 'rb') as f:
                pdf_content = f.read()
        except Exception:
            return "Unable to read the PDF file"

    pdf_stream = BytesIO(pdf_content)

    # -------- pdfplumber extraction --------
    MAX_PAGES = 8  # only process first 8 pages

    # pdfplumber
    text_pdfplumber = ""
    try:
        with pdfplumber.open(pdf_stream) as pdf:
            for page in pdf.pages[:MAX_PAGES]:
                text_pdfplumber += page.extract_text() or ""
    except Exception:
        print("⚠️ Unable to read the PDF file with pdfplumber")

    # PyPDF2
    text_pypdf2 = ""
    try:
        pdf_stream.seek(0)
        reader = PyPDF2.PdfReader(pdf_stream)
        for page in reader.pages[:MAX_PAGES]:
            text_pypdf2 += page.extract_text() or ""
    except Exception:
        print("⚠️ Unable to read the PDF file with PyPDF2")

    # fitz (PyMuPDF)
    text_pymupdf = ""
    try:
        pdf_stream.seek(0)
        with suppress_stderr():
            with fitz.open(stream=pdf_stream, filetype="pdf") as doc:
                for page in doc[:MAX_PAGES]:
                    text_pymupdf += page.get_text() or ""
    except Exception:
        print("⚠️ Unable to read the PDF file with fitz")


    
    # -------- Combine all extracted text --------
    

    combined_text = (
        text_pymupdf.strip() +
        text_pdfplumber.strip() +
        text_pymupdf.strip() +
        text_pypdf2.strip() +
        text_pdfplumber.strip() 
        # combined_text2.strip()
    )
    

    upper_text = combined_text.upper()
    print("combined_text_len",len(upper_text))
    
    first_8_pages = get_first_n_pages(pdf_content, n=8)
    if "GO DIGIT GENERAL" in upper_text or "U66010PN2016PLC167410" in combined_text:
        combined_text += upload_pdf_to_gemini(first_8_pages)
    elif "BAJAJ ALLIANZ" in upper_text or "U66010PN2000PLC015329" in combined_text:
        combined_text += upload_pdf_to_gemini(first_8_pages)
    elif "GENERALI" in upper_text or "U66030MH2006PLC165287" in combined_text:
        combined_text += upload_pdf_to_gemini(first_8_pages)
    elif not combined_text or len(combined_text) <= 1500:
        combined_text += upload_pdf_to_gemini(first_8_pages)
    # elif not combined_text or len(combined_text) <= 1500:
    #     combined_text += upload_pdf_to_gemini(pdf_confirst_8_pagestent)

    # -------- Clean the combined text --------
    combined_text = combined_text.replace('\n', ' ').replace('\r\n', ' ').replace('\r', ' ')
    combined_text = re.sub(r'\s+', ' ', combined_text)
    print("combined_text_len",len(upper_text))

    # upper_text = combined_text.upper()
    # if "GO DIGIT GENERAl" in upper_text or "U66010PN2016PLC167410" in combined_text:
    #     combined_text = upload_pdf_to_gemini(pdf_content)
    # elif "BAJAJ ALLIANZ" in upper_text or "U66010PN2000PLC015329" in combined_text:
    #     combined_text = upload_pdf_to_gemini(pdf_content)
    #     # combined_text = gemini_text + combined_text
    # # if "SBI" in upper_text or "0061736" in combined_text:
    # #     return upload_pdf_to_gemini(pdf_content) + combined_text
    # elif not combined_text or len(combined_text) <= 1500:
    #     combined_text = upload_pdf_to_gemini(pdf_content)

    return combined_text



def download_and_process_pdf(url):
    """Download and process a single PDF file."""
    try:
        response = requests.get(url, timeout=60)
        if response.status_code == 200:
            pdf_content = response.content
            extracted_text = extract_text_from_pdf1(pdf_content)
            return {"file_name": url, "status": "Success", "text": extracted_text}
        else:
            return {"file_name": url, "status": "Failed", "error": "Download failed"}
    except Exception as e:
        return {"file_name": url, "status": "Failed", "error": str(e)}
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from tqdm import tqdm
from rest_framework.response import Response
def process_pdf_task(file_name, base_url, person_code2, first_name, last_name, url1, system_prompt, user_prompt,filepath):
    """Download, extract, process, and prepare data for submission for a single PDF."""
    url = f"{base_url}{file_name}"
    print(url)
    output={}
    try:
        response = requests.get(url, timeout=60)
        if response.status_code != 200:
            return {"file_name": file_name, "status": "Failed", "error": "Failed to download PDF."}

        try:
         
            pdf_content = response.content
            extracted_text = extract_text_from_pdf1(pdf_content)
            if not extracted_text:
                raise ValueError("Failed to extract text from the PDF.")

            # Use enhanced processing with retry logic
            output = process_text_with_retry(file_name,extracted_text, system_prompt, user_prompt, max_retries=15)
            
            # Additional fallback: if still no insurance company, try OCR extraction
            if not output.get("Insurance_Company_Name") or output["Insurance_Company_Name"] == "None":
                print("🔄 Trying OCR extraction as fallback...")
                ocr_text = upload_pdf_to_gemini(pdf_content)
                if ocr_text and ocr_text != "[OCR Extraction Failed]":
                    output = process_text_with_retry(file_name,ocr_text, system_prompt, user_prompt, max_retries=15)
            output['person_code'] = person_code2
            output["first_name"] = first_name
            output["last_name"] = last_name
            file_name1= "_".join(file_name.split("_")[2:])  
            output["file_name"] = file_name
            output["new_file_name"] = file_name1
            output["url"] = url1
            if url1=="demo":
                output["bucket_file_path"]=f"uat/motor_datasheet/{file_name}"
            elif url1=="live":
                output["bucket_file_path"] =f"live/motor_datasheet/{file_name}"
            output["Upload_type"]="Multiple_upload"
        
            status = "Success"
            
        except Exception as e:
         
            status = f"Failure: {str(e)}"


        json_payload = json.dumps(output)

        # Determine the correct URL
        post_url = (
            'https://erp.tecdata.in/api/ocr/data'
            if url1 == "live"
            else 'https://demo.tecdata.in/api/ocr/data'
        )

        headers = {'Content-Type': 'application/json'}
        post_response = requests.post(post_url, data=json_payload, headers=headers)

        if post_response.status_code == 200:
            return {
                "file_name": file_name,
                "status": status,
                "Policy_no":output["Policy_No"],
                
                "response_text": post_response.text
            }
            
        else:
            return {
                "file_name": file_name,
                "status": "Failed",
                "error": f"Failed to post data to server. Status Code: {post_response.status_code}",
                "response_text": post_response.text
            }

    except requests.exceptions.RequestException as e:
        return {"file_name": file_name, "status": "Failed", "error": f"Request error: {str(e)}"}
    except Exception as e:
        return {"file_name": file_name, "status": "Failed", "error": str(e)}


#############################working#####################################
import os
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
import json
from rest_framework.response import Response
import requests
from django.conf import settings

def background_pdf_processing(data):
    """Handle PDF uploads and processing."""
    # Validate input
    if "file" not in data or "url" not in data:
        return Response({"error": "No file or URL provided."}, status=status.HTTP_400_BAD_REQUEST)
    category=data["type"]
    # print(category)
    
    if category=="Motor":
        pdf_files = data["file"].split(",") 

        person_code2 = data["person_code"]  
        first_name = data["first_name"]
        last_name = data["last_name"]
        url1 = data["url"]
        filepath = data.get("bucket_file_path")

        # employee_type=request.data['employee_type']
        # detail_emp_code=request.data['detail_emp_code']
        category=data["type"]
        # print(category)
        
        if category=="Motor":
            if "test" in data:
                test=data["test"]
                if url1=="live":
                    # base_url = "https://erp.tecdata.in/motor_ocr_policy/ocr_pdf/"
                    base_url="https://erpproject.blr1.digitaloceanspaces.com/live/motor_datasheet/"
                    # base_url="https://erp.tecdata.in/motor_policy_file/datasheet_uploads/"
                elif url1=="demo":
                    # base_url = "https://demo.tecdata.in/motor_ocr_policy/ocr_pdf/"
                    # base_url="https://demo.tecdata.in/motor_policy_file/datasheet_uploads/"
                    base_url="https://erpproject.blr1.digitaloceanspaces.com/uat/motor_datasheet/"
                # print(base_url)
                from django.conf import settings
                import os
                system_prompt_path = os.path.join(settings.BASE_DIR, 'api', 'System_prompt.txt')
                # print("System prompt path:", system_prompt_path)

                with open(system_prompt_path, "r", encoding="utf-8") as system_prompt1:
                    system_prompt = system_prompt1.read()

                # Path for user prompt
                user_prompt_path = os.path.join(settings.BASE_DIR, 'api', 'user_prompt.txt')
                # print("User prompt path:", user_prompt_path)

                with open(user_prompt_path, "r", encoding="utf-8") as user_prompt1:
                    user_prompt = user_prompt1.read()


                results = optimized_processing(
                pdf_files=pdf_files,
                process_pdf_task=process_pdf_task,
                base_url=base_url,
                person_code2=person_code2,
                first_name=first_name,
                last_name=last_name,
                url1=url1,
                filepath=filepath,
                # employee_type=employee_type,
                # detail_emp_code=detail_emp_code,
                system_prompt=system_prompt,
                user_prompt=user_prompt
            )


                return Response(results, status=status.HTTP_200_OK)
            else:
                if "manual" not in data:
                    if 'file' not in dict(data):
                        return Response({'error': 'No file provided.'}, status=status.HTTP_400_BAD_REQUEST)
                    pdf_file = data['file']
                    # print(pdf_file)
                    # pdf_file=pdf_file.replace(" ","_")
                    person_code2 = data['person_code']
                    first_name=data['first_name']
                    last_name=data['last_name']
                    url1=data['url']
                    employee_type=data['employee_type']
                    detail_emp_code=data['detail_emp_code']
                    if url1=="live":
                        # base_url = "https://erp.tecdata.in/motor_ocr_policy/ocr_pdf/"
                        base_url="https://erpproject.blr1.digitaloceanspaces.com/live/motor_datasheet/"
                        # base_url="https://erp.tecdata.in/motor_policy_file/datasheet_uploads/"
                    elif url1=="demo":
                        # base_url = "https://demo.tecdata.in/motor_ocr_policy/ocr_pdf/"
                        # base_url="https://demo.tecdata.in/motor_policy_file/datasheet_uploads/"
                        base_url="https://erpproject.blr1.digitaloceanspaces.com/uat/motor_datasheet/"
                    # print(base_url)
                    results=[] 
                    
                    url = f"{base_url}{pdf_file}"
                    print(url)
                    import requests
                    response = requests.get(url)
                    # print(response)
                    import os
                    from django.conf import settings

                    if response.status_code != 200:
                        results.append({"file_name": url, "status": "Failed", "error": "Failed to download PDF."})
                    pdf_content = response.content
                    text = extract_text_from_pdf1(pdf_content)
                    system_prompt_path = os.path.join(settings.BASE_DIR, 'api', 'System_prompt.txt')
                    # print(system_prompt_path)
                    with open(system_prompt_path, "r", encoding="utf-8") as system_prompt1:
                        system_prompt = system_prompt1.read()
                    user_prompt_path = os.path.join(settings.BASE_DIR, 'api', 'user_prompt.txt')
                    # print("User prompt path:", user_prompt_path)

                    with open(user_prompt_path, "r", encoding="utf-8") as user_prompt1:
                        user_prompt = user_prompt1.read()
                    try:
                        try:
                            output = process_text(pdf_file,text, system_prompt, user_prompt)
                            if output["Insurance_Company_Name"]==None:
                                output = process_text(pdf_file,text, system_prompt, user_prompt)   
                        except Exception as e:
                            error_trace = traceback.format_exc()
                            print("Exception occurred while processing text:", error_trace)
                            error_playload = {
                                "file_name": pdf_file,
                                "error":error_trace
                                
                            }
                            if url1 == "live":
                                post_url = 'https://erp.tecdata.in/api/ocr/data-status-update'
                            else:  # demo
                                post_url = 'https://demo.tecdata.in/api/ocr/data-status-update'

                            headers = {'Content-Type': 'application/json'}
                            requests.post(post_url, json=error_playload, headers=headers)

                            # Return a simple JSON response to client with file_name only
                            return JsonResponse({"file_name": pdf_file, "error":error_trace}, status=200)
                        
                        # Safe to use `output` now
                        output["detail_emp_code"] = detail_emp_code
                        output["employee_type"] = employee_type
                        output["person_code"] = person_code2  
                        output["first_name"] = first_name
                        output["last_name"] = last_name
                        file_name1 = "_".join(pdf_file.split("_")[2:])
                        output["file_name"] = pdf_file
                        output["new_file_name"] = file_name1
                        output["url"] = url1
                        output["bucket_file_path"] = filepath 
                        output["Upload_type"] = "Single_upload"

                        json_payload = json.dumps(output)

                        if url1 == "live":
                            post_url = 'https://erp.tecdata.in/api/ocr/data'
                        else:  # demo
                            post_url = 'https://demo.tecdata.in/api/ocr/data'
                        headers = {'Content-Type': 'application/json'}

                        if not text or text == "No text could be extracted from the PDF":
                            message = "Unable to read the PDF document."
                            post_response = requests.post(post_url, data=message, headers=headers)
                            return JsonResponse({"message": message}, status=400)

                        post_response = requests.post(post_url, data=json_payload, headers=headers)

                        if post_response.status_code == 200:
                            # return Response(output) 
                            return Response(post_response.json())
                        else:
                            return JsonResponse({"message": "Failed to retrieve response from server."}, status=post_response.status_code)

                    except Exception as e:
                        traceback_str = traceback.format_exc()
                        error_playload = {
                                "file_name": pdf_file,
                                "error":traceback_str
                                
                            }
                        if url1 == "live":  
                            post_url = 'https://erp.tecdata.in/api/ocr/data-status-update'
                        else:  # demo
                            post_url = 'https://demo.tecdata.in/api/ocr/data-status-update'

                        headers = {'Content-Type': 'application/json'}

                        requests.post(post_url, json=error_playload, headers=headers)

                        # Return a simple JSON response to client with file_name only
                        return JsonResponse({"file_name": pdf_file , "error":traceback_str}, status=200)
                else:
                    # print(data['manual'])
                    if 'file' not in dict(data):
                        return Response({'error': 'No file provided.'}, status=status.HTTP_400_BAD_REQUEST)
                    pdf_file = data['file']
                    # print(request.data)
                    # pdf_file=pdf_file.replace(" ","_")
                    person_code2 = data['person_code']
                    first_name=data['first_name']
                    last_name=data['last_name']
                    url1=data['url']
                    employee_type=data['employee_type']
                    detail_emp_code=data['detail_emp_code']
                    manual=data['manual']
                    datasheet_id=data['datasheet_id']
                    if url1=="live":
                        # base_url = "https://erp.tecdata.in/motor_ocr_policy/ocr_pdf/"
                        base_url="https://erpproject.blr1.digitaloceanspaces.com/live/motor_datasheet/"
                        # base_url="https://erp.tecdata.in/motor_policy_file/datasheet_uploads/"
                    elif url1=="demo":
                        # base_url = "https://demo.tecdata.in/motor_ocr_policy/ocr_pdf/"
                        # base_url="https://demo.tecdata.in/motor_policy_file/datasheet_uploads/"
                        base_url="https://erpproject.blr1.digitaloceanspaces.com/uat/motor_datasheet/"
                    # print(base_url)
                    results=[] 
                    
                    url = f"{base_url}{pdf_file}"
                    print(url)
                    import requests
                    response = requests.get(url)
                    # print(response)
                    import os
                    from django.conf import settings

                    if response.status_code != 200:
                        results.append({"file_name": url, "status": "Failed", "error": "Failed to download PDF."})
                    pdf_content = response.content
                    text = extract_text_from_pdf1(pdf_content)
                    system_prompt_path = os.path.join(settings.BASE_DIR, 'api', 'System_prompt.txt')
                    # print(system_prompt_path)
                    with open(system_prompt_path, "r", encoding="utf-8") as system_prompt1:
                        system_prompt = system_prompt1.read()
                    user_prompt_path = os.path.join(settings.BASE_DIR, 'api', 'user_prompt.txt')
                    # print("User prompt path:", user_prompt_path)

                    with open(user_prompt_path, "r", encoding="utf-8") as user_prompt1:
                        user_prompt = user_prompt1.read()
                    try:
                        try:
                            output = process_text(pdf_file,text, system_prompt, user_prompt)
                            if output["Insurance_Company_Name"]==None:
                                output = process_text(pdf_file,text, system_prompt, user_prompt)   
                        except Exception as e:
                            error_trace = traceback.format_exc()
                            print("Exception occurred while processing text:", error_trace)
                            error_playload = {
                                "file_name": pdf_file,
                                "error":error_trace
                                
                            }
                            if url1 == "live":
                                post_url = 'https://erp.tecdata.in/api/ocr/data-status-update'
                            else:  # demo
                                post_url = 'https://demo.tecdata.in/api/ocr/data-status-update'

                            headers = {'Content-Type': 'application/json'}
                            requests.post(post_url, json=error_playload, headers=headers)

                            # Return a simple JSON response to client with file_name only
                            return JsonResponse({"file_name": pdf_file, "error":error_trace}, status=200)
                        
                        # Safe to use `output` now
                        output["detail_emp_code"] = detail_emp_code
                        output["employee_type"] = employee_type
                        output["person_code"] = person_code2  
                        output["first_name"] = first_name
                        output["last_name"] = last_name
                        file_name1 = "_".join(pdf_file.split("_")[2:])
                        output["file_name"] = pdf_file
                        output["new_file_name"] = file_name1
                        output["url"] = url1
                        output["bucket_file_path"] = filepath 
                        output["Upload_type"] = "Single_upload"
                        output['manual']=manual
                        output['datasheet_id']=datasheet_id
                        json_payload = json.dumps(output)
                        # print(output)
                        if url1 == "live":
                            post_url = 'https://erp.tecdata.in/api/ocr/manual-data'
                        else:  # demo
                            post_url = 'https://demo.tecdata.in/api/ocr/manual-data'
                        headers = {'Content-Type': 'application/json'}

                        if not text or text == "No text could be extracted from the PDF":
                            message = "Unable to read the PDF document."
                            post_response = requests.post(post_url, data=message, headers=headers)
                            return JsonResponse({"message": message}, status=400)

                        post_response = requests.post(post_url, data=json_payload, headers=headers)

                        if post_response.status_code == 200:
                            # return Response(output) 
                            return Response(post_response.json())
                        else:
                            return JsonResponse({"message": "Failed to retrieve response from server."}, status=post_response.status_code)

                    except Exception as e:
                        traceback_str = traceback.format_exc()
                        error_playload = {
                                "file_name": pdf_file,
                                "error":traceback_str
                                
                            }
                        if url1 == "live":  
                            post_url = 'https://erp.tecdata.in/api/ocr/data-status-update'
                        else:  # demo
                            post_url = 'https://demo.tecdata.in/api/ocr/data-status-update'

                        headers = {'Content-Type': 'application/json'}

                        requests.post(post_url, json=error_playload, headers=headers)

                        # Return a simple JSON response to client with file_name only
                        return JsonResponse({"file_name": pdf_file , "error":traceback_str}, status=200)
            
        
    elif category=="Life":
        from api.life_ocr_pdf import life_background_processing
        return life_background_processing(data)
    elif category=="General":
        from api.general_ocr_pdf import generate_policy_output
        return generate_policy_output(data)
    elif category=="Health":
        from api.health_ocr_pdf import extract_text_from_pdf
        return extract_text_from_pdf(data)
    else:
        from api.bank_details import background_processing
        return background_processing(data)

            
import threading
import requests
import json
from rest_framework.response import Response
from rest_framework import status
from django.views.decorators.csrf import csrf_exempt

@csrf_exempt
@api_view(['POST'])
def api_upload_pdf(request):
    # print(request)
    if request.method == 'POST':
        if 'file' not in request.data:
            return Response({'error': 'No file provided.'}, status=status.HTTP_400_BAD_REQUEST)

        data = dict(request.data)
        # print(data)
        
        if data["type"]=="Motor":
        

            threading.Thread(target=background_pdf_processing, args=(data,)).start()
            return Response({'message': 'Upload started, processing in background.'}, status=status.HTTP_202_ACCEPTED)
        else:
            return background_pdf_processing(data)