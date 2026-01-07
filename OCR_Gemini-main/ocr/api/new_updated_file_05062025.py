from django.shortcuts import render, redirect
from django.contrib import messages
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from io import BytesIO
import PyPDF2
import time
import random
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
API_KEYS = [
    "AIzaSyBwKV4IjFuGEldhvubzdjk4dQ0pC1MnK8Q",
    "AIzaSyAACYtUu2QM7HxFAXffnnF6R4UzGod9SBc",
    "AIzaSyCEdNzuHTKfyNQcBfjhqywmfHqzx8eA1OE",
    "AIzaSyDNdrcGJKP40D7dwB-0EHN_3crdplKE4h0"
    
]
MODELS = ["models/gemini-1.5-flash","models/gemini-1.5-flash-8b","models/gemini-1.5-flash-002"]  
MODEL_CONFIG = {
    "temperature": 0.5,        
    "top_p": 0.85,             
    "top_k": 40,               
    "max_output_tokens": 7000, 
}

current_api_key = random.choice(API_KEYS)
genai.configure(api_key=current_api_key)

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



def upload_pdf_to_gemini(pdf_content, model_name=None):
    """Uploads a PDF (binary data) to Gemini and extracts text."""
    selected_model = model_name if model_name else random.choice(MODELS)
    model = genai.GenerativeModel(model_name=selected_model, generation_config=MODEL_CONFIG)
    print(f"🚀 Using OCR model: {selected_model}")

    try:
        response = model.generate_content(
            contents=[
                "You are an advanced OCR system. Extract the full text from this PDF **without summarizing**. "
                "Ensure that all text, including policy schedules, tables, and details from all pages, is included. "
                "Preserve line breaks, paragraphs, and lists. Do not summarize or omit any information.",
                {"mime_type": "application/pdf", "data": pdf_content}
            ]
        )
        return response.text if hasattr(response, "text") else "[No text extracted]"
    except Exception as e:
        print(f"⚠️ OCR failed: {str(e)}")
        return f"[OCR Extraction Failed] {str(e)}"

total_tokens_used = 0
def gemini_output(text, system_prompt, user_prompt, model_name=None, retries=5, initial_delay=5):
    global total_tokens_used
    """Generates AI response using Gemini models with model preference and fallback on rate limits."""
    
    # selected_model = model_name if model_name else "models/gemini-1.5-flash"
    selected_model = model_name if model_name else random.choice(MODELS)
    # print(f"🚀 Using  model: {selected_model}")
    delay = initial_delay
    attempt = 0

    while attempt < retries:
        try:
            model = genai.GenerativeModel(model_name=selected_model, generation_config=MODEL_CONFIG)
            response = model.generate_content(f"{system_prompt}\n\n{text}\n\n{user_prompt}")
            
            if hasattr(response, "token_usage"):
                total_tokens_used += response.token_usage.total_tokens
            elif hasattr(response, "usage"):
                total_tokens_used += response.usage.total_tokens
       
            return response.text

        except Exception as e:
            error_msg = str(e)
            if "429" in error_msg:
                remaining_models = [m for m in MODELS if m != selected_model]
                if not remaining_models:
                    attempt += 1
                    continue
                selected_model = random.choice(remaining_models)
                
            else:
                print("🛑 Non-rate-limit error occurred. Aborting.")
                return f"🚨 Request failed: {error_msg}"


        attempt += 1

    return "🚨 All attempts failed due to repeated rate limits or errors."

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
        "Insurance_Company_Name": ["insurance_company_name_in_the_text","insurance_company_name","insurance_company_name_in_the_text(uppercase)"],
        "Policy_No": ["policy_no","policy_number_with_special_character_only_get_policy_number_from_your_policy_details"],
        "Policy_Insurance_Date": ["date_&_signature_of_proposal/renewal_notice_(yyyy-mm-dd)","date_of_issue","policy_insurance_date_(yyyy-mm-dd)_specifically_for_royal_sundaram_general_insurance_company_limited","date_of_issue_(yyyy-mm-dd)","data_of_issue","date_&_signature_of_proposal/renewal_notice","Policy_Insurance_Date","policy_insurance_date_(yyyy-mm-dd)","policy_insurance_date_or_renewal_notice_date_(yyyy-mm-dd)","date_&_signature_of_proposal/renewal_notice_(yyyy-mm-dd)","policy_insurance_date_or_renewal_notice_date","policy_insurance_date","policy_insurance_date_or_renewal_notice_date","date_&_signature_of_proposal/renewal_notice"],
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
        # "Address": ["customer_address", "customer_address_or_address"],
        "Phone_no": [
            "customer_phone_number",
            "customer_phone_number_(if_this_characters_available_in_text_'*',_'xxx',_or_'xxx'_give_null)"
        ],
        "Email_id": [
            "customer_email_address",
            "customer_email_id","email_address",
            "customer_email_address_(if_this_characters_available_in_text_'*',_'xxx',_or_'xxx'_give_null)"
        ],
        "Registration_No": ["1-registration_number","2-registration_no.","3-registration_no","6-vehicle_registration_no.",
            "vehicle_no","vehicle_registration_no_(if_have_text_like_new_vehicle_or_new_or_new_vehicle_give_null)",
            "registration_mark",
            "registration_number","vehicle_registration_no1",
            "vehicle_registration_no",
            "vehicle_registration_no_(if_have_text_like_new_vehicle_or_new__or_new_vehicle_give_null)"
        ],
        "Seating_Capacity":["seating_capacity_(including_driver)","carrying_capacity"],
        "Address":["address","customer_address_(full_address_including_street,_city,_state,_and_any_additional_address_lines)","customer_address","check_overall_text_to_get_give_customer_address_(full_address_including_street,_city,_state,_and_any_additional_address_lines)"],
        "Engine_No": ["engine_no"],
        "Chassis_No": ["chassis_no","chassis_no."],
        "Have_you_registered_your_vehicle": ["have_you_registered_your_vehicle","have_you_registered_your_vehicle?", "have_you_registered_your_vehicle_(based_on_vehicle_number_yes_or_no)",
            "have_you_registered_your_vehicle",
            "have_you_registered_your_vehicle_(based_on_vehicle_number_yes_or_no)"
        ],
        "Year_of_Manufacture": ["year_of_manufacture","year_of_regn"],
        "GST_Other_TP": ["gst_on_other_liability_cover"],
        "GST_OD": ["gst_on_own_damage_section"],
        "GST_TP": ["gst_on_basic_liability_premium"],
        "CGST": ["total_cgst"],
        "SGST": ["total_sgst"],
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
        "Month_of_Manufacture": ["month_of_manufacture"],
        "Age_of_Vehicle": ["age_of_vehicle"],
        "Type_of_Vehicle": ["type_of_vehicle"],
        "EV_Y/N": ["e_vehicle?","ev?","e_vehicle_or_it_is_electronic_vehicle?(based_on_vehicle_make_and_model)(only_yes_or_no)",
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
        "Type_of_body":["type_of_body_for_miscellaneous"],
        "Commercial_Vehicle_Type":["gccv_(commercial_vehicle)","gccv"],
        "CC": ["cc/kw_or_cubic_capacity","cc", "cc/kw", "cubic_capacity","cubic_capacity_/_kilo_watt_/_gross_vehicle_weight_/_horsepower"],
        "Make": ["make_of_vehicle(iffco)","make","for__model_what_will_be_the_make_which_was_in_the_given_list_or_make","for_model_what_will_be_the_make_which_was_in_the_given_list_or_make"],
        "Model": ["model","vehicle_name(iffco)"],
        "Fuel_Type": ["fuel_type","fuel_type(based_on_vehicle_make_and_model)","fuel_type_(based_on_vehicle_make_and_model) "],
        "Sub_Fuel_Type": ["sub_fuel_type","pccv_fuel_type", "pccv_fuel_type_or_sub_fuel_type","pccv_fuel_type_or_sub_fuel_type_(based_on_vehicle_make_and_model)"],
        # "CPA1": ["under_section_iv", 
        #     "personal_accident_benefits_under_section_iv_-rs.1,500,000/-_________n____________________________cpa_or_pa_cover_for_owner_driver_in__premium_details_(not_sub-total),cpa_(should_not_be_1500000),",
        #     "personal_accident_benefits_under_section_iv_-rs.1,500,000/-",
        #     "cpa","under_section_iv-_rs.1,500,000","personal_accident_benefits_under_section",
        #     "cpa_or_pa_cover_for_owner_driver(not_sub-total)",
        #     "cpa_or_pa_cover_for_owner_driver",
        #     "under_section_iv-_rs.1,500,000,",
        #     "cpa_or_pa_cover_for_owner_driver_in__premium_details_(not_sub-total)",
        #     "personal_accident_benefits_under_section,"
        # ],
        "CPA":[
    "cpa_or_compulsory_personal_accident_(cpa)add_(personal_accident_cover)",
    "cpa","pa_owner_driver_csi_rs_1500000(amount)", 
    "pa_owner_driver",
    "cpa_or_compulsory_personal_accident_(cpa)add_(personal_accident_cover)_without_adding_legal_liability_(amount)",
    "cpa_or_pa_cover_for_owner_driver_in__premium_details_(not_sub-total)(amount)",
],

        # "CPA":["विकगत_दघरटना/personal_accident","total_pa_premium","total_cpa_without_adding_legal_liability","cpa_without_adding_legal_liability(amount)",
        #            "pa_cover_for_owner_-_driver_under_section_iii_(csi)_rs.1500000.00*(amount)","personal_accident_benefits_under_section_iv_-rs.1,500,000/-cpa_or_pa_cover_for_owner_driver_in__premium_details_(not_sub-total),cpa_(should_not_be_1500000)personal_accident_benefits_under_section_iv_-rs.1,500,000/-cpa_or_pa_cover_for_owner_driver_in__premium_details_(not_sub-total),cpa_(should_not_be_1500000),",
        #            "personal_accident_benefits_under_section_iv_-rs.1,500,000/-","cpa","cpa_or_pa_cover_for_owner_driver_in__premium_details_(not_sub-total)(amount)",
        #            "personal_accident_benefits_under_sectio","cpa_or_pa_only_owner_driver",
        #            "pa_cover_for_owner_-_driver_under_section_iii_csi_rs.1500000__without_adding_legal_liability_to_driver_(amount)",
        #            "total_personal_accident_benefits",
        #            "cpa_or_pa_cover_for_owner_driver(not_sub-total)(amount)","cpa_or_pa_cover_for_owner_driver_without_adding_legal_liability_(amount)",
        #            "personal_accident_cover-unnamed_si_50000_per_persons(amount)","compulsory_personal_accident_-si1500000_period_(amount)",
        #            "total_cpa_or_total_personal_accident_premium_add_(personal_accident_cover)_without_adding_legal_liability_(amount)",
        #            "total_amount__personal_accident_benefits(amount)","cpa_or_compulsory_personal_accident_(cpa)add_(personal_accident_cover)_without_adding_legal_liability_(amount)",
        #            "pa_benefits_-_section_iii","cpa_(amount)",
                   
        #            "cpa_or_compulsory_personal_accident_(cpa)add_(personal_accident_cover)__(amount)"
    # ],
        # "CPA3":["total_cpa","total_cpa","total_cpa_or_total_personal_accident_premium","cpa_or_compulsory_personal_accident_(cpa)"],
        "Two_Wheeler_Category":["two-wheeler_category"],
        # "Total_TP_Premium1":["total_liability_premium_(b)","tp_premium_or_total_liability_premium"],
        "Add_On_covers":["total_add_on_premium_(c)","total_add\xadon_cover_premium_(b)",'total_add\xadon_cover_premium_(b)(liberty)'],
        "NCB": ["ncb_discount_amount(go_digit)_put_if_it_is_negative","ncb_(%)","bonus_discount_is_ncb","ncb_discount_amount(go_digit)","ncb_(%)(if_percent_is_give_means_it_as_ncb_value)","ncb_or_no_claim_bonus_(without_percentage_only_value)","ncb","no_claim_bonus", "ncb_or_no_claim_bonus", "ncb_or_no_claim_bonus_(without_percentage_only_value_)","no_claim_bonus_(20%)"],
        "Basic_OD_Premium": ["basic_od_premium", "basic_od_premium_or_total_basic_owm_damage_premium"],
        "Total_OD_Premium": ["total_own_damage_premium(a)(universal)","total_od_premium","gross_od(a)","total_own_damage_premium_(a)_(magma)","total_own_damage_premium_(a)_or_total_(a)","total_own_damage_premium_(a)or_total(a)","total_own_damage_premium_(subtract_if_having_experience_based_discount)","total_owm_damage_premium_(subtract_if_having_experience_based_discount)","total_own_damage_premium_(a)","total_owm_damage_premium", "total_owm_damage_premium(subtract_if_having_experience_based_discount)"],
        # "Basic_TP_Premium1": ["legal_liability_cover","basic_liability_premium","basic_tp_premium", "basic_tp_premium_or_basic_liability_premium", "basic_tp_premium_or_basic_premium_including_premium_for_tppd"],
        # "Total_TP_Premium": ["कु_ल/total__िविधक_दाियतव_legal_liability_(amount)","कु_ल/total__िविधक_दाियतव_legal_liability","total_liability_premium_(b)-1","total_liability_premium_(b)","tp_premium_or_total_liability_premium","total_tp_premium","total_tp_premium_(amount)","कु_ल/total_tp_premium_(amount)","tp_premium_or_total_liability_premium_extraction","(b)_total_liability_premium","tp_premium","total_legal_liability_premium_or_total_liability_premium_(b)","total_liability_premium_or_total_liability_premium","tp_premium_or_total_liability_premium","total_liability_premium_or_total_liability_premium", "total_liability_premium","total_liability_premium_(b)"],
        "NET_Premium": ['what_is_the_net_premium_?',"total_premium_(sec_i)(reliance)",'net_premium_in_rs(amount)',"net_premium_(rs)(amount)","net_premium_in_rs(amount)","total_package_premium_(sec_i_+_ii_+_iii)","पीिमयम_premium","total_consideration_or_total_(a+b+c+d+e)","net_premium_or_total_consideration_or_net_premium_(b)","net_premium_or_total_consideration","net_premium", "net_premium_or_net_liability_premium","net_premium_or_net_liability_premium_or_gross_od_&_tp"],
        "GST_Amount1": ["total_gst_amount_(like_igst,_cgst,_sgst,_other_liability_cover)","total_gst_amount_(like_igst,cgst,sgst,other_liability_cover)","total_gst_amount","total_gst_amount(like_igst,cgst,sgst,other_liability_cover)","gst_amount","GST_Amount","GST_Amount1","total_gst_amount(like_igst,cgst,sgst)"],
        "Total": ["total(rounded_off)(united)","total", "total_or_total_premium_or_total_premium","total_premium","amount_collected","final_premium","total_premium_collected"],
        "RTO_location": ["rto_location"],
        "RTO_state": ["rto_state","rto_state_first_two_letters_for_number_plate","rto_state_first_two_letters"],
        "RTO_location_city": ["rto_location_city","RTO_location","what_is_the_rto_location_city?","registration_authority","registration_authority_is_the_rto_location_city_for_royal_company_(based_on_address)","what_is_registration_authority","what_is_registration_authorit"],
        "RTO_city_code": ["based_on_the_rto_location_city_give_the_number_plate_code_(remove_space)",
            "based_on_the_rto_location_city_give_the_number_plate_code","number_plate_code",
            "based_on_the_rto_location_city_give_the_number_plate_code(remove_space)","based_on_the_rto_location_city_give_the_number_plate_code_(remove_space"
        ],
        # "Vehicle_Number":["what_is_the_registration_number_and_vehicle_number?","what_is_the_registration_number","what_is_the_registration_no.","what_is_the_registration_no","what_is_the_registration_mark","what_is_the_registration_mark_&_no.","what_is_the_vehicle_registration_no.","what_is_the_पंजी._संखया_regn._number","what_is_the_regi istration_mark_&_place","what_is_the_registrationnumber"],
        # "Vehicle_Number":None,
        "PA_Driver":["pa_cover_for_owner_-_driver_under_section_iii_csi","pa_cover_for_owner_-_driver_under_section_iii_(csi)","pa_cover_for_owner_-_driver_under_section_iii_(csi)_rs.15,00,000.00*","pa_cover_for_owner_-_driver_under_section_iii_csi_rs.1,500,000"],
        "all_tp":["add_legal_liability_(paid_driver/cleaner,_coolies,_commercial/private_purpose)","add_legal_liability_(to_paid_driver_,_to_paid_employees_,for_any_other_extra,paid_driver/cleaner,_coolies,_commercial/private_purpose)",
            "add_legal_liability_(to_paid_driver),_to_paid_employees,_for_any_other_extra,paid_driver/cleaner,_coolies,_commercial/private_purpose)"
            ,"add_legal_liability_(to_paid_driver,_to_paid_employees,_for_any_other_extra,_paid_driver/cleaner,_coolies,_commercial/private_purpose)"
            ,"add_legal_liability_(to_paid_driver,_to_paid_employees,_for_any_other_extra,paid_driver/cleaner,_coolies,_commercial/private_purpose)"],
        # "Two_Package_Category_Type":["package_type","package_type_or_package_category(should_have_standalone_od,standalone_tp,bundled,comprehensive_package)"],
        # "Car_Package_Category_Type":["package_type","package_type_or_package_category(should_have_standalone_od,standalone_tp,bundled,comprehensive_package)"],
        # "Commercial_Package_Category_Type":["package_type","package_type_or_package_category(should_have_standalone_od,standalone_tp,bundled,comprehensive_package)"],
        "Vizza_code": ["agent_license_code-1","partner_code_or_agency_code_or_intermediary_code_or_broker_code_or_intermediary_code_or_agent_license_code_or_business_source","partner_code_or_agency_code_or_intermediary_code_or_broker_code,_intermediary_code_or_agent_license_code_or_business_source","agent_license_code","partner_code_or_agency_code_or_intermediary_code_or_broker_code,_intermediary_code_or_agent_license_code","partner_code_or_agency_code_or_intermediary_code_or_broker_code,_intermediary_code","partner_code_or_agency_code_or_intermediary_code_or_broker_code","partner_code"],
        "Vizza_name": ["agent_name","partner_name_or_agency_name_or_intermediary_name_or_broker_name_or_agent_name","partner_name_or_agency_name_or_intermediary_name_or_broker_name_or_agent_name","partner_name","partner_name_or_agency_name_or_intermediary_name_or_broker_name"]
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


    if formatted_data.get("EV_Y/N") in ["yes", "Yes"]:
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
        if ("Private Car Policy-Stand-alone Own Damage" in text or "STAND-ALONE OWN DAMAGE POLICY FOR PRIVATE CAR" in text or "STAND-ALONE MOTOR OWN DAMAGE POLICY - PRIVATE CAR" in text or "Stand-Alone Own Damage Private Car Insurance Policy" in text):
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
    "FUTURE GENERALI INDIA INSURANCE COMPANY LIMITED",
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
    "ROYAL SUNDARAM GENERAL INSURANCE COMPANY LIMITED"
]

def find_insurance_company(insurance_company_name):
    for company in insurance_companies:
        first_word = company.split()[0].lower()
        

        if first_word in insurance_company_name.lower():
        
            return company
        
           
    return None




def process_text(text, system_prompt, user_prompt):

    extracted_data = {}
    output = gemini_output(text, system_prompt, user_prompt)
    cleaned_output = output.replace('** ', '').replace("Here are the details extracted from the provided text:\n", "").replace("**", "")
    cleaned_output1 = cleaned_output.replace(" : ", '": "').replace(": ", '": "').replace(" :", '": "')
    cleaned_output1 = cleaned_output1.replace('\\', '').replace('\"\"', '').replace('\"','').replace('/"','').strip()
    lines = [line.strip() for line in cleaned_output1.split('\n') if line.strip()]
    data_dict = {}
    for line in lines:
        if ':' in line:  
            key, value = line.split(':', 1)
            key = key.strip().replace(' ', '_').lower().lstrip('*_')
            value = value.strip().strip('"').rstrip(',')
            if value.lower() == "null" or value == '':
                data_dict[key] = None
            else:
                data_dict[key] = value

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

    
    
#########################################################################################################
##############################################TOTAL___PREMIUM#############################################
    keys_to_check_total = [
        "total",
        "total_or_total_premium_or_total_premium",
        "total_premium","total_policy_premium_(a+b)(sbi)",
        "amount_collected","total_premium_collected","final_premium","total_premium(hdfc)",
    ]


    value_counts_total = {}

    for key in keys_to_check_total:
        value = data_dict.get(key)
        if value != 'null' and value is not None:
            value_counts_total[value] = value_counts_total.get(value, 0) + 1

    if value_counts_total:
    
        most_common_value_total = max(value_counts_total, key=value_counts_total.get)
        if most_common_value_total is None:
        
            del value_counts_total[None]

            if value_counts_total:
                most_common_value_total = max(value_counts_total, key=value_counts_total.get)
            else:
                most_common_value_total = None
    else:
        most_common_value_total = None  

    data_dict["total"] = most_common_value_total
    data_dict["total_or_total_premium_or_total_premium"] = most_common_value_total
    data_dict["total_premium"] = most_common_value_total
    data_dict["final_premium"] = most_common_value_total
    

#########################################################################################################
    # Keys related to Registration_No
    keys_to_registration_no = [
        "1-registration_number", "2-registration_no.", "3-registration_no", "6-vehicle_registration_no.",
        "vehicle_no", "vehicle_registration_no_(if_have_text_like_new_vehicle_or_new_or_new_vehicle_give_null)",
        "registration_mark", "registration_number", "vehicle_registration_no1",
        "vehicle_registration_no","vehicle_registration_no","what_is_the_registrationnumber","registration_mark_no_1",
        "vehicle_registration_no_(if_have_text_like_new_vehicle_or_new__or_new_vehicle_give_null)","vehicle_no"
    ]

    # Keys related to Vehicle_Number
    keys_to_vehicle_number = ["what_is_the_regi istration_mark_&_place","3-registration_no",'6-vehicle_registration_no.','vehicle_no',
        "what_is_the_registration_number_and_vehicle_number?", "what_is_the_registration_number",
        "what_is_the_registration_no.", "what_is_the_registration_no", "what_is_the_registration_mark",
        "what_is_the_registration_mark_&_no.", "what_is_the_vehicle_registration_no.",
        "what_is_the_पंजी._संखया_regn._number", "what_is_the_regi istration_mark_&_place",'what_is_the_पंजी._संखया_regn._number',
        "what_is_the_registrationnumber","vehicle_registration_no_(if_have_text_like_new_vehicle_or_new__or_new_vehicle_give_null)"
    ]
    reg_number=["vehicle_registration_no1","registrationno.","registration_no1","vehicle_no1","registration_mark",
              "registration_mark_no_1", "what_is_the_registration_number_and_vehicle_number?", "what_is_the_registration_number",
              "what_is_the_registration_no.","'what_is_the_registration_no","what_is_the_registration_mark",
              "what_is_the_registration_mark_&_no.","what_is_the_vehicle_registration_no.","what_is_the_पंजी._संखया_regn._number",
              "what_is_the_registration_mark_&_place","1-registration_number","2 2-registration_no.","3-registration_no",
              "6-vehicle_registration_no.","vehicle_no","vehicle_registration_no_(if_have_text_like_new_vehicle_or_new_or_new_vehicle_give_null)",
              "registration_number","vehicle_registration_no","what_is_the_registrationnumber","vehicle_registration_no_(if_have_text_like_new_vehicle_or_new__or_new_vehicle_give_null)",
              "what_is_the_regi istration_mark_&_place"
              
              
              ]
    # Combine all keys for processing
    keys_to_registration_combined = reg_number+keys_to_vehicle_number+keys_to_registration_no
    # Step 1: Check for 'new' in any value
    contains_new = False
    value_counts_registration = {}

    for key in keys_to_registration_combined:
        value = data_dict.get(key, None)
        if isinstance(value, str):
            value = value.strip().lower()
            if 'new' in value:
                contains_new = True
                break

    if contains_new:
        most_common_registration_value = "new"
    else:
        
        for key in keys_to_registration_combined:
            value = data_dict.get(key)
           
            if value not in (None, 'null', '', 'none'):
                value_counts_registration[value] = value_counts_registration.get(value, 0) + 1

        # Step 3: Get the most frequent valid value
        if value_counts_registration:
            most_common_registration_value = max(value_counts_registration, key=value_counts_registration.get)
        else:
            most_common_registration_value = None

    # Step 4: Update all keys with the result
    for key in keys_to_registration_combined:
        data_dict[key] = most_common_registration_value

    # Standardized keys
    if most_common_registration_value:
        data_dict["Registration_No"] = most_common_registration_value.replace("-", "").replace(" ", "")
        data_dict["Vehicle_Number"] = most_common_registration_value.replace("-","").replace(" ","")
    else:
        data_dict["Registration_No"] = None  # Or fallback/default value
        data_dict["Vehicle_Number"] = None
    

    # print("Final Registration Number:", most_common_registration_value)

##############################################NET___PREMIUM#############################################
    keys_to_net_premium = [
    "पीिमयम_premium","पीिमयम_premium","total_package_premium_(a+b)_(amount_magma)",
    "total_consideration_or_total_(a+b+c+d+e)","total_package_premium_(a+b)_(magma)",
    "net_premium_or_total_consideration_or_net_premium_(b)","total_premium_(sec_i)(reliance)",
    "net_premium_or_total_consideration",'net_premium_in_rs(amount)',"net_premium_in_rs(amount)",
    "net_premium","total_package_premium_(sec_i_+_ii_+_iii)","net_premium(universal)",
    "net_premium_or_net_liability_premium","पीिमयम_premium_or_taxable_value(`)","net_premium_(a+b)taxable_value_(liberty)",
    "net_premium_or_net_liability_premium_or_gross_od_&_tp","total_package_premium_(sec_i_+_ii_+_iii)",
    "net_premium(go_digit)","net_premium_(a+b+c+d)(tata)","net_premium_(bajaj)","net_premium(sbi)","amount(inr)_net_premium",
'what_is_the_net_premium_?',
    "amount(inr)net_premium-(bajaj)","net_premium_(a+b+c)","net_premium(bajaj)(amount)","net_premium1",
    "description_net_premium","net_premium_(a+b+c+d)taxable_value","net_premium_(a+b)taxable_value_(liberty)",
]

    value_counts_net_premium = {}
    for key in keys_to_net_premium:
        value = data_dict.get(key)
        # print(value)
        if value != 'null' and value is not None:
            value_counts_net_premium[value] = value_counts_net_premium.get(value, 0) + 1

    if value_counts_net_premium:
    
        most_common_value_net_premium = max(value_counts_net_premium, key=value_counts_net_premium.get)
        if most_common_value_net_premium is None:
        
            del value_counts_net_premium[None]

            if value_counts_net_premium:
                most_common_value_net_premium = max(value_counts_net_premium, key=value_counts_net_premium.get)
            else:
                most_common_value_net_premium = None
    else:
        most_common_value_net_premium = None 
    
    for key in keys_to_net_premium:
        data_dict[key] = most_common_value_net_premium
    
    data_dict["पीिमयम_premium"] = most_common_value_net_premium
    data_dict["total_package_premium_(sec_i_+_ii_+_iii)"] = most_common_value_net_premium
    data_dict["पीिमयम_premium_or_taxable_value(`)"] = most_common_value_net_premium
    data_dict["total_consideration_or_total_(a+b+c+d+e)"] = most_common_value_net_premium
    data_dict["net_premium_or_total_consideration_or_net_premium_(b)"] = most_common_value_net_premium
    data_dict["net_premium_or_total_consideration"] = most_common_value_net_premium
    data_dict["net_premium"] = most_common_value_net_premium
    data_dict["net_premium_or_net_liability_premium"] = most_common_value_net_premium
    data_dict["net_premium_or_net_liability_premium_or_gross_od_&_tp"] = most_common_value_net_premium
#############################################################################################################
#########################################################################################################
##############################################TOTAL TP PREMIUM#############################################
    keys_to_check_tp_premium = [
        "(b)_total_liability_premium", 
        "total_liability_premium_or_total_liability_premium",
        "tp_premium_or_total_liability_premium", 
        "total_liability_premium_or_total_liability_premium",'net_(b)',
        "total_liability_premium","tp_premium_or_total_liability_premium",
        'net_liability_premium_(a+b)_=_ii','total_liability_premium(go_digit)',
        "total_liability_premium_(b)","total_liability_premium_(b)-1",'total_legal_liability_premium_or_total_liaability_premium_(b)',
        'total_legal_liability','net_liability_premium_(a+b)','total_cpa_without_adding_legal_liability','(b)_total_liability_premium',
        "tp_premium","total_legal_liability_premium_or_total_liability_premium_(b)","total_liability_premium_(b)","tp_premium_or_total_liability_premium"
    ]
    value_counts_tp_premium = {}
    for key in keys_to_check_tp_premium:
        value = data_dict.get(key)
        if value != 'null' and value is not None:
            value_counts_tp_premium[value] = value_counts_tp_premium.get(value, 0) + 1

    if value_counts_tp_premium:
    
        most_common_value_tp_premium = max(value_counts_tp_premium, key=value_counts_tp_premium.get)
    
        if most_common_value_tp_premium is None:
            
            del value_counts_tp_premium[None]

            if value_counts_tp_premium:
                most_common_value_tp_premium = max(value_counts_tp_premium, key=value_counts_tp_premium.get)
            else:
                most_common_value_tp_premium = None
        else:
            most_common_value_tp_premium = most_common_value_tp_premium
            
    else:
        most_common_value_tp_premium = None  

    
    
    for key in keys_to_check_tp_premium:
        data_dict[key] = most_common_value_tp_premium
        
    data_dict["Total_TP_Premium"] = most_common_value_tp_premium
    data_dict["total_liability_premium_(b)-1"] = most_common_value_tp_premium
    # data_dict["TP"] = most_common_value_tp_premium
    # data_dict["total_legal_liability"] = most_common_value_tp_premium
    data_dict["total_liability_premium"] = most_common_value_tp_premium
    data_dict["tp_premium"] = most_common_value_tp_premium
    data_dict["total_liability_premium_(b)"] = most_common_value_tp_premium
    data_dict["total_liability_premium_(b)"] = most_common_value_tp_premium
    data_dict["tp_premium_or_total_liability_premium"] = most_common_value_tp_premium
    # data_dict["add_overall_legal_liability"] = most_common_value_tp_premium
    data_dict["(b)_total_liability_premium"] = most_common_value_tp_premium
    data_dict["total_liability_premium_or_total_liability_premium"] = most_common_value_tp_premium
    data_dict["tp_premium_or_total_liability_premium"] = most_common_value_tp_premium
    data_dict["total_legal_liability_premium_or_total_liability_premium_(b)"] = most_common_value_tp_premium
    # data_dict["total_legal_liability"] = most_common_value_tp_premium

        
    data_dict = remove_parentheses_text(data_dict)

    for date_key in ["date_of_issue_(yyyy-mm-dd)","policy_insurance_date","Policy_Insurance_Date","Risk_Start_Date","policy_insurance_date_or_renewal_notice_date_(yyyy-mm-dd)","date_&_signature_of_proposal/renewal_notice","Policy_Insurance_Date","date_&_signature_of_proposal/renewal_notice",
        "policy_insurance_date","policy_issue_date","risk_start_date","risk_end_date","policy_insurance_date_or_renewal_notice_date",
        "risk_start_date_or_period_of_policy_starts_date_from_or_period_of_insurance_from_date_or_policy_period_from_date_or_od_cover_period_valid_from_date_or_from_00",
        "risk_start_date_or_period_of_policy_starts_date_from_or_period_of_insurance_from_date_or_policy_period_from_date_or_od_cover_period_valid_from_date_or_from_00", 
        "risk_end_date_or_period_of_policy_end_date_to_period_of_insurance_to_date_or_policy_period_date_to_or_od_cover_period_valid_till_date_or_to_midnight_of_date_or_period_of_insurance_end_date",
        "Risk_Start_Date","Policy_Insurance_Date","date_&_signature_of_proposal\renewal_notice","policy_insurance_date_or_renewal_notice_date"
,"risk_end_date_or_period_of_policy_end_date_to_period_of_insurance_to_date_or_policy_period_date_to_or_od_cover_period_valid_till_date_or_to_midnight_of_date_or_period_of_insurance_end_date_(yyyy-mm-dd)"]:
        if date_key in data_dict:
            
            data_dict[date_key] = format_date(data_dict[date_key])

    for key in ["net_premium", "total_liability_premium", "total_owm_damage_premium", "basic_od_premium", "basic_tp_premium", "basic_tp_premium_or_basic_liability_premium", "basic_od_premium_or_total_basic_owm_damage_premium", "gst_amount", "total", "igst@18%", "total_gst_on_basic_liability_premium", "total_gst_on_other_liability_cover", "total_gst_on_own_damage_section", "cubic_capacity", "cpa", "under_section_iv-_rs.1,500,000", "personal_accident_benefits_under_section", "cgst", "sgst", "ncb", "no_claim_bonus_(20%)", "pa_cover_for_paid_driver"]:
        if key in data_dict:
            data_dict[key] = remove_currency_symbols(data_dict[key])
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
    formatted_data_dict["Vehicle_Number"] =  formatted_data_dict["Registration_No"]  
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
        elif formatted_data_dict["Insurance_Company_Name"] == "FUTURE GENERALI INDIA INSURANCE COMPANY LIMITED":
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


    
##########################################################################################################################################
    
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

    if formatted_data_dict.get('Insurance_Company_Name') and  "RELIANCE" in formatted_data_dict["Insurance_Company_Name"]:
            formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict.get("place_date_(reliance_date)(yyyy-mm-dd)") or formatted_data_dict.get("place_date_(reliance_date)")
            if formatted_data_dict["Policy_Insurance_Date"] == None:
                formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict["Policy_Insurance_Date"]
            formatted_data_dict["Total"]=formatted_data_dict.get("what_is_the_total_premium_payable_amount?")
                
    elif formatted_data_dict.get('Insurance_Company_Name') and  "MAGMA" in formatted_data_dict["Insurance_Company_Name"]:
        if "date_of_issue_(magma)" in formatted_data_dict:
                formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict["date_of_issue_(magma)"]
        elif "date_of_issue_(yyyy-mm-dd)(magma)" in formatted_data_dict:
            formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict["date_of_issue_(yyyy-mm-dd)(magma)"] 
        if formatted_data_dict["Policy_Insurance_Date"] == None:
            formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict["Policy_Insurance_Date"]
        if  formatted_data_dict["NET_Premium"]=="0.00" or formatted_data_dict["NET_Premium"]==None:
            formatted_data_dict["NET_Premium"]=formatted_data_dict.get("total_package_premium(a+b)(amount_magma)")
        if "MISCELLANEOUS GROUP OF VEHICLES POLICY" in text:
            formatted_data_dict["Commercial_Vehicle_Type"] = "miscellaneous"
        formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("Total_TP_Premium", 0))+safe_float(formatted_data_dict.get("Total_OD_Premium", 0))
        formatted_data_dict["Insurance_Company_Name"] = "MAGMA HDI GENERAL INSURANCE COMPANY LIMITED"
            
            
            
  
        
        
        
    elif formatted_data_dict.get('Insurance_Company_Name') and  "ICICI" in formatted_data_dict["Insurance_Company_Name"]:
        if "policy_issued_on(yyyy-mm-dd)" in formatted_data_dict:
                formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict["policy_issued_on(yyyy-mm-dd)"]
        if formatted_data_dict["Policy_Insurance_Date"] == None:
            formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict["Policy_Insurance_Date"]
            
            
    elif formatted_data_dict.get('Insurance_Company_Name') and "IFFCO TOKIO GENERAL INSURANCE COMPANY LIMITED" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["Total_TP_Premium"] = formatted_data_dict.get("net_(b)(amount)", 0)
        if formatted_data_dict["Total_TP_Premium"]==None or formatted_data_dict["Total_TP_Premium"]==0.00:           
            formatted_data_dict["Total_TP_Premium"] = formatted_data_dict.get("net_(b)", 0)
        formatted_data_dict["NET_Premium"] = formatted_data_dict.get("premium/taxable_value_rs(amount)", 0)
        if formatted_data_dict["NET_Premium"]==None or formatted_data_dict["NET_Premium"]==0.00:
            formatted_data_dict["NET_Premium"] = formatted_data_dict.get("premium/taxable_value_rs.", 0)
        formatted_data_dict["Total"] = formatted_data_dict.get("gross_premium_payable(amount)", 0) 
        if formatted_data_dict["Total"]==None or formatted_data_dict["Total"]==0.00:
            formatted_data_dict["Total"] = formatted_data_dict.get("gross_premium_payable_rs", 0)


    elif formatted_data_dict.get('Insurance_Company_Name') and "NATIONAL" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get('ैकस_योगयमूलय/taxablevalue(`)', 0.00))
        if formatted_data_dict["NET_Premium"] == 0.00:
            formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("योगयमूलय/taxablevalue", 0.00))
            if formatted_data_dict["NET_Premium"] == 0.00:
                formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("पीिमयम_premium_(national_net_amount)", 0.00))
                if formatted_data_dict["NET_Premium"] == 0.00:
                    formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get( 'पीिमयम_premium', 0.00))
                    if formatted_data_dict["NET_Premium"] == 0.00:
                        formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get( 'पीिमयम_premium_or_taxable_value(`)', 0.00))
        formatted_data_dict["CPA"] = safe_float(formatted_data_dict.get("विकगत_दघरटना/personal_accident", 0))
        if formatted_data_dict["Total_OD_Premium"]=="0.00" or formatted_data_dict["Total_OD_Premium"]==None:
            formatted_data_dict["Total_TP_Premium"]=formatted_data_dict["NET_Premium"]
        if safe_float(formatted_data_dict.get("Total_OD_Premium")) == 0.00 and formatted_data_dict["NET_Premium"] == 0.00:
            formatted_data_dict["NET_Premium"] = data_dict.get("Total_TP_Premium", most_common_value_tp_premium)
            formatted_data_dict["Basic_TP_Premium"] = str(safe_float(formatted_data_dict["NET_Premium"]) - safe_float(formatted_data_dict["CPA"]))
        if safe_float(formatted_data_dict.get("Total_OD_Premium")) == 0.00:
            if safe_float(formatted_data_dict.get("own_damage_premium")) != 0.00:
                formatted_data_dict["Total_OD_Premium"]=formatted_data_dict.get("own_damage_premium")
            elif safe_float(formatted_data_dict.get("own_damage_premium")) == 0.00:
                if safe_float(formatted_data_dict.get("total_own_damage_premium(a)"))!=0.00:
                    formatted_data_dict["Total_OD_Premium"]=formatted_data_dict.get('total_own_damage_premium(a)')
                else:
                    formatted_data_dict["Total_OD_Premium"]=safe_float(formatted_data_dict.get('calculated_od_premium'))
          
          
          
          
    elif formatted_data_dict.get('Insurance_Company_Name') and "ROYAL" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("taxable_premium", 0))
        formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("policy_issued_on")
        if formatted_data_dict["Policy_Insurance_Date"]==None:
            formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("invoice/issuance_date")
            if formatted_data_dict["Policy_Insurance_Date"]==None:
                formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("policy_issued_on(yyyy-mm-dd)")
                if formatted_data_dict["Policy_Insurance_Date"]==None:
                    formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("invoice/issuance_date(yyyy-mm-dd)")
        formatted_data_dict["Total"] = formatted_data_dict.get("total_premium_payable(royal)")
        if formatted_data_dict["Total"]=="0.00" or formatted_data_dict["Total"]==None:
            formatted_data_dict["Total"] = formatted_data_dict.get("premium_amount_(rs.)(royal)")
            if formatted_data_dict["Total"]=="0.00" or formatted_data_dict["Total"]==None:
                formatted_data_dict["Total"] = formatted_data_dict.get("amount(royal)")
                if formatted_data_dict["Total"]=="0.00" or formatted_data_dict["Total"]==None:
                    formatted_data_dict["Total"] = formatted_data_dict.get("gross_premium(royal)")
                    if formatted_data_dict["Total"]=="0.00" or formatted_data_dict["Total"]==None:
                        formatted_data_dict["Total"] = formatted_data_dict.get("what_is_the_total_premium(in_rs.)__for_royal_sundaram")

        
    elif formatted_data_dict.get('Insurance_Company_Name') and "LIBERTY " in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["Total"]=formatted_data_dict.get('total_policy_premium(liberty)') or formatted_data_dict.get('premium_amount_(including_service_tax(libertry)')
        formatted_data_dict["Insurance_Company_Name"] = "LIBERTY GENERAL INSURANCE COMPANY LIMITED"
        if formatted_data_dict["Add_On_covers"]!="0.00" or formatted_data_dict["Add_On_covers"]!=None:
                formatted_data_dict["Total_OD_Premium"]= safe_float(formatted_data_dict.get("Total_OD_Premium", 0))+ safe_float(formatted_data_dict.get("Add_On_covers", 0))
        formatted_data_dict["Total_TP_Premium"] = str(safe_float(formatted_data_dict.get("Total_TP_Premium"))+safe_float(formatted_data_dict.get("CPA")))
        formatted_data_dict["NET_Premium"] =formatted_data_dict.get("net_premium_(a+b+c+d)taxable_value") or formatted_data_dict.get("net_premium_(a+b)taxable_value_(liberty)")
        formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("policy_issued_on")
        if formatted_data_dict["Policy_Insurance_Date"]==None:
            formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("policy_issued_on(yyyy-mm-dd)")
            
    
            
    elif formatted_data_dict.get('Insurance_Company_Name') and "UNITED" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict.get("policy_issued_on") or formatted_data_dict.get("invoice/issuance_date")
        if formatted_data_dict["Total_OD_Premium"]==None or formatted_data_dict["Total_OD_Premium"]=="0.00" or formatted_data_dict["Total_OD_Premium"]=="0.0":
            formatted_data_dict["Total_OD_Premium"]=formatted_data_dict.get("gross_od(a)")
        if formatted_data_dict["Total_TP_Premium"]==None or formatted_data_dict["Total_TP_Premium"]=="0.00" or formatted_data_dict["Total_TP_Premium"]=="0.0" or formatted_data_dict["Total_TP_Premium"]==0.0:
            formatted_data_dict["Total_TP_Premium"]=formatted_data_dict.get("gross_tp(b)")
            if formatted_data_dict["Total_TP_Premium"]==None or formatted_data_dict["Total_TP_Premium"]=="0.00" or formatted_data_dict["Total_TP_Premium"]=="0.0":
                formatted_data_dict["Total_TP_Premium"]=str(safe_float(formatted_data_dict["NET_Premium"])-safe_float(formatted_data_dict["Total_OD_Premium"]))
                
                
                
                
    elif formatted_data_dict.get('Insurance_Company_Name') and "ORIENTAL" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict.get("policy_issued_on")
        formatted_data_dict["Total_OD_Premium"] = formatted_data_dict.get("motor_total_od")
        if "-" in str(formatted_data_dict["Total_OD_Premium"]):
            formatted_data_dict["Total_OD_Premium"] = formatted_data_dict.get("motor_total_od(oriental)")
            if "-" in str(formatted_data_dict["Total_OD_Premium"]):
                formatted_data_dict["Total_OD_Premium"] = formatted_data_dict.get("od_total")         
        formatted_data_dict["NET_Premium"] = formatted_data_dict.get("gross_premium")
        if formatted_data_dict["NET_Premium"]=="0.00" or formatted_data_dict["NET_Premium"]==None:
            formatted_data_dict["NET_Premium"]=formatted_data_dict["gross_premium_(oriental)"]

    elif formatted_data_dict.get('Insurance_Company_Name') and "ZUNO" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["Insurance_Company_Name"] = "ZUNO GENERAL INSURANCE COMPANY LIMITED"
        formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("policy_issued_on(yyyy-mm-dd)") or formatted_data_dict.get("policy_issued_on")
        
        
    elif formatted_data_dict.get('Insurance_Company_Name') and "FUTURE" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("policy_issued_on(yyyy-mm-dd)") or formatted_data_dict.get("policy_issued_on")
        

    elif formatted_data_dict.get('Insurance_Company_Name') and "SHRIRAM" in formatted_data_dict['Insurance_Company_Name']:
        if "MISCELLANEOUS CLASS D" in text:
            formatted_data_dict["Commercial_Vehicle_Type"] = "miscellaneous"
        if formatted_data_dict["Policy_Insurance_Date"]==None or formatted_data_dict["Policy_Insurance_Date"]=="Policy Insurance Date not found":
            formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("Risk_Start_Date")
        
    elif formatted_data_dict.get('Insurance_Company_Name') and "GO DIGIT" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["Insurance_Company_Name"]="GO DIGIT GENERAL INSURANCE COMPANY LIMITED"
        formatted_data_dict["Policy_No"]=formatted_data_dict.get("policy_number") or formatted_data_dict.get("Policy_No")
        formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("policy_issue_date(go_digit)") or formatted_data_dict.get("invoice/issuance_date(yyyy-mm-dd)") or formatted_data_dict.get("policy_issued_on(yyyy-mm-dd)")
        formatted_data_dict["Total_TP_Premium"]=formatted_data_dict.get("total_act_premium") or formatted_data_dict.get("total_liability_premium(go_digit)")
        values = [
                formatted_data_dict.get("calculated_od_premium"),
                formatted_data_dict.get("total_od_premium()"),
                formatted_data_dict.get("total_od_premium(amount)")
            ]
        values = [v for v in values if v is not None]
        count_dict = {}
        for v in values:
            count_dict[v] = count_dict.get(v, 0) + 1
        if count_dict:
            most_common_value = max(count_dict, key=count_dict.get)  
            formatted_data_dict["Total_OD_Premium"] = most_common_value
        else:
            formatted_data_dict["Total_OD_Premium"] = None 
        if formatted_data_dict["Total_TP_Premium"]==None or formatted_data_dict["Total_TP_Premium"]=="0.00" and (formatted_data_dict["Total_OD_Premium"]=="0.00" or formatted_data_dict["Total_OD_Premium"]==None):
            formatted_data_dict["Total_TP_Premium"]=safe_float(formatted_data_dict.get("net_premium(go_digit)")) or formatted_data_dict.get("पीिमयम_premium_or_taxable_value(`)")
        if formatted_data_dict["Total_TP_Premium"]==None or formatted_data_dict["Total_TP_Premium"]=="0.00":
            formatted_data_dict["Total_OD_Premium"]=safe_float(formatted_data_dict.get("net_premium(go_digit)")) or formatted_data_dict.get("पीिमयम_premium_or_taxable_value(`)")

        if "Digit Compulsory Personal Accident Policy Cover (Owner Driver)" in text:
            formatted_data_dict["CPA"]=formatted_data_dict.get("net_premium_(_digit_compulsory_personal_accident_)")
            formatted_data_dict["Total"]=safe_float(data_dict.get("total_premium")) or formatted_data_dict.get("total_payable_in_rs(amount)")+safe_float(formatted_data_dict.get("final_premium(_digit_compulsory_personal_accident_)"))

            formatted_data_dict["NET_Premium"]=(safe_float(formatted_data_dict["Total_OD_Premium"])+safe_float(formatted_data_dict["CPA"]))
        else:
            formatted_data_dict["NET_Premium"]=formatted_data_dict.get("net_premium(go_digit)")
            
            
            
    elif formatted_data_dict.get('Insurance_Company_Name') and "KOTAK" in formatted_data_dict["Insurance_Company_Name"]:
        formatted_data_dict["Insurance_Company_Name"]="KOTAK MAHINDRA GENERAL INSURANCE COMPANY LIMITED"
        formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict.get("invoice/issuance_date(yyyy-mm-dd)") or formatted_data_dict.get("invoice/issuance_date")
        formatted_data_dict["NET_Premium"] = formatted_data_dict["premium/taxable_value_rs."]
        if formatted_data_dict["NET_Premium"]=="0.00" or formatted_data_dict["NET_Premium"]==None:
            formatted_data_dict["NET_Premium"]=formatted_data_dict["total_package_premium_(a+b)_(magma)"]
            if formatted_data_dict["NET_Premium"]=="0.00" or formatted_data_dict["NET_Premium"]==None:
                formatted_data_dict["NET_Premium"]=formatted_data_dict["taxable_premium"]
                if formatted_data_dict["NET_Premium"]=="0.00" or formatted_data_dict["NET_Premium"]==None:
                    formatted_data_dict["NET_Premium"]=formatted_data_dict["total_value_of_supply_(rs.)(kotak)"]
        formatted_data_dict["Total_TP_Premium"] = safe_float(formatted_data_dict["NET_Premium"]) - safe_float(formatted_data_dict["Total_OD_Premium"])
        if formatted_data_dict["Total_TP_Premium"]==None or formatted_data_dict["Total_TP_Premium"]==0.00:
            formatted_data_dict["Total_TP_Premium"]=formatted_data_dict.get("total_legal_liabilitytotal_liability_premium_(b)")



    elif formatted_data_dict.get('Insurance_Company_Name') and "HDFC" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["Insurance_Company_Name"]="HDFC ERGO GENERAL INSURANCE COMPANY LIMITED"
        formatted_data_dict["Total_OD_Premium"] = safe_float(formatted_data_dict.get("net_own_damage_premium_(a)(hdfc)", 0))
        if formatted_data_dict["Total_OD_Premium"]==0.00 or formatted_data_dict["Total_OD_Premium"]==None:
            formatted_data_dict["Total_OD_Premium"] = safe_float(formatted_data_dict.get("Total_OD_Premium", 0))
        if formatted_data_dict["Total_TP_Premium"] == 0.00 or formatted_data_dict["Total_TP_Premium"] == None:
            formatted_data_dict["NET_Premium"] = formatted_data_dict["Total_OD_Premium"]
        if formatted_data_dict["Total"]==0.00 or formatted_data_dict["Total"]==None:
            formatted_data_dict["Total"]=formatted_data_dict.get("total_premium(hdfc)")
        formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict.get("invoice/issuance_date(yyyy-mm-dd)") or formatted_data_dict.get("invoice/issuance_date")
        
        
        
    elif formatted_data_dict.get('Insurance_Company_Name') and ("NEW INDIA" in formatted_data_dict["Insurance_Company_Name"] or "ASSURANCE" in formatted_data_dict["Insurance_Company_Name"] or "THE NEW INDIA ASSURANCE COMPANY LIMITED" in formatted_data_dict["Insurance_Company_Name"]):
        if formatted_data_dict["Total_OD_Premium"]==0.00 or formatted_data_dict["Total_OD_Premium"]==None or formatted_data_dict["Total"] == "0.00":
            formatted_data_dict["Total_OD_Premium"] = safe_float(formatted_data_dict.get("total_od_premium(amount)",0.00))
            if formatted_data_dict["Total_OD_Premium"]==0.00 or formatted_data_dict["Total_OD_Premium"]==None or formatted_data_dict["Total"] == "0.00":
                formatted_data_dict["Total_OD_Premium"] = safe_float(data_dict.get("total_od_premium",0.00))
                if formatted_data_dict["Total_OD_Premium"]==0.00 or formatted_data_dict["Total_OD_Premium"]==None or formatted_data_dict["Total"] == "0.00":
                    formatted_data_dict["Total_OD_Premium"] = safe_float(data_dict.get("calculated_od_premium",0.00))
        if formatted_data_dict["Total_TP_Premium"]==0.00 or formatted_data_dict["Total_TP_Premium"]==None or formatted_data_dict["Total_TP_Premium"]=="0.00":
            formatted_data_dict["Total_TP_Premium"]=formatted_data_dict.get("total_legal_liabiilitytotal_liability_premium_(b)") or formatted_data_dict.get('कु_ल/total__िवविधक_दाियतव_legal_liability')    
        if formatted_data_dict["Total"]==0.00 or formatted_data_dict["Total"]==None or formatted_data_dict["Total"] == "0.00":
            formatted_data_dict["Total"] = safe_float(formatted_data_dict.get("total_payable_in_rs(amount)",0.00))  
            if formatted_data_dict["Total"]==0.00 or formatted_data_dict["Total"]==None:
                formatted_data_dict["Total"] = safe_float(formatted_data_dict.get("total_payable_in_rs",0.00))
        if formatted_data_dict["Total"] == 0.00 or formatted_data_dict["Total"] == None or formatted_data_dict["Total"] == "0.00":
            formatted_data_dict["Total"]=formatted_data_dict.get('total_payable_in_rs(amount)')
        formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("net_premium_in_rs(amount)",0.00)) or safe_float(formatted_data_dict.get("net_premium_in_rs",0.00)) or formatted_data_dict.get("NET_Premium")
        if formatted_data_dict["NET_Premium"] == 0.00 or formatted_data_dict["NET_Premium"] == None:
            formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("net_premium_in_rs",0.00))
            if formatted_data_dict["NET_Premium"] == 0.00 or formatted_data_dict["NET_Premium"] == None:
                formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("net_premium",0.00))
                if formatted_data_dict["NET_Premium"] == 0.00 or formatted_data_dict["NET_Premium"] == None:
                    formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("net_premium_(rs)",0.00))
                    if formatted_data_dict["NET_Premium"] == 0.00 or formatted_data_dict["NET_Premium"] == None:
                        formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("net_premium_or_total_consideration_or_net_premium_(b)",0.00))
                        if formatted_data_dict["NET_Premium"] == 0.00 or formatted_data_dict["NET_Premium"] == None:
                            formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get('net_premium_(rs)(amount)',0.00))
                            if formatted_data_dict["NET_Premium"] == 0.00 or formatted_data_dict["NET_Premium"] == None:
                                formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get('पीिमयम_premium_or_taxable_value(`)',0.00))
        
        else:
            if formatted_data_dict["Total_OD_Premium"] == "0.00" or formatted_data_dict["Total_OD_Premium"]==None:
                formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict["Total_TP_Premium"])



    elif formatted_data_dict.get('Insurance_Company_Name') and "CHOLAMANDALAM" in formatted_data_dict.get('Insurance_Company_Name', ''):
        formatted_data_dict["Total"] = safe_float(formatted_data_dict.get("amount_collected(cholamandalam_ms_general_insurance_company)", 0))
        if formatted_data_dict["Total"] == 0.0 or formatted_data_dict["Total"] ==0.00 or formatted_data_dict["Total"] is None:
            formatted_data_dict["Total"] = safe_float(formatted_data_dict.get("amount_collected(cholamandalam_ms_general_insurance_company__be_the_total_amount)", 0))
            if formatted_data_dict["Total"] == 0.0 or formatted_data_dict["Total"] ==0.00 or formatted_data_dict["Total"] is None:
                formatted_data_dict["Total"] = safe_float(data_dict.get("amount_collected", 0))
                if formatted_data_dict["Total"] == 0.0 or formatted_data_dict["Total"] ==0.00 or formatted_data_dict["Total"] is None:
                    formatted_data_dict["Total"] = safe_float(data_dict.get("total_premium_collected", 0))
        formatted_data_dict["NET_Premium"] = formatted_data_dict.get('total_premium_(a+a1+b+c)')
        if formatted_data_dict["NET_Premium"] == 0.0 or formatted_data_dict["NET_Premium"] ==0.00 or formatted_data_dict["NET_Premium"] is None:
            formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("total_consideration_or_total_(a+b+c+d+e)or_total_premium_(a+a1+b+c)", 0))
        if formatted_data_dict["NET_Premium"] == 0.0 or formatted_data_dict["NET_Premium"] ==0.00 or formatted_data_dict["NET_Premium"] is None:
            formatted_data_dict["NET_Premium"] = safe_float(data_dict.get('total_package_premium_(sec_i_+_ii_+_iii)', 0))
            if formatted_data_dict["NET_Premium"] == 0.0 or formatted_data_dict["NET_Premium"] ==0.00 or formatted_data_dict["NET_Premium"] is None:
                formatted_data_dict["NET_Premium"] = safe_float(data_dict.get('total_package_premium', 0))
                if formatted_data_dict["NET_Premium"] == 0.0 or formatted_data_dict["NET_Premium"] ==0.00 or formatted_data_dict["NET_Premium"] is None:
                    formatted_data_dict["NET_Premium"] = safe_float(data_dict.get('total_consideration(amount)(chola)', 0))
        formatted_data_dict["Total_OD_Premium"]= (safe_float(formatted_data_dict.get("total_premium_(a)", 0))+ safe_float(formatted_data_dict.get("Add_On_covers", 0))) or safe_float(formatted_data_dict.get("total(a)", 0))
        if formatted_data_dict["Total_OD_Premium"]== None or formatted_data_dict["Total_OD_Premium"]=="0.00":
            formatted_data_dict["Total_OD_Premium"]= safe_float(formatted_data_dict.get("total(a)", 0))
        formatted_data_dict["Total_TP_Premium"] = safe_float(formatted_data_dict["NET_Premium"])-safe_float(formatted_data_dict.get("Total_OD_Premium", 0))
        
            
    elif formatted_data_dict.get('Insurance_Company_Name') and "SBI" in formatted_data_dict['Insurance_Company_Name']:
            if "MISCELLANEOUS VEHICLES" in text.upper():
                formatted_data_dict["Commercial_Vehicle_Type"]="miscellaneous"
            if "Mahindra &amp" in text:
                formatted_data_dict["Type_of_body"]="AGRICULTURAL TRACTORS"
            formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("policy_issued_on(yyyy-mm-dd)") or formatted_data_dict.get("policy_issued_on") 
            formatted_data_dict["NET_Premium"]=formatted_data_dict.get("net_premium(sbi)")
            if formatted_data_dict["NET_Premium"] == "0.00" or formatted_data_dict["NET_Premium"]==None or formatted_data_dict["NET_Premium"] == 0.00:
                if formatted_data_dict["Total_OD_Premium"]==None or formatted_data_dict["Total_OD_Premium"]=="0.00":
                    formatted_data_dict["NET_Premium"]=formatted_data_dict["total_legal_liabilitytotal_liaability_premium_(b)"]
                else:
                    formatted_data_dict["NET_Premium"] = formatted_data_dict["total_policy_premium_(a+b)(sbi)"]
            formatted_data_dict["Total_TP_Premium"] = safe_float(formatted_data_dict["NET_Premium"])-safe_float(formatted_data_dict["Total_OD_Premium"])
            if formatted_data_dict["Total_OD_Premium"] == "0.00" or formatted_data_dict["Total_OD_Premium"]==None:
                formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict["Total_TP_Premium"])
            else:
                formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict["NET_Premium"])
                
                
                
                
                
    elif formatted_data_dict.get('Insurance_Company_Name') and "TATA" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("what_is_the_net_premium_?", "0.00"))
        if formatted_data_dict["NET_Premium"] == "0.00" or formatted_data_dict["NET_Premium"]==None:
            formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("net_premium_(a+b+c+d)(tata)", "0.00"))
            if formatted_data_dict["NET_Premium"] == "0.00" or formatted_data_dict["NET_Premium"]==None:
                formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("net_premium_(a+b+c+d)", "0.00"))
                if formatted_data_dict["NET_Premium"] == "0.00" or formatted_data_dict["NET_Premium"]==None:
                    formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("what_is_the_net_premium_?", "0.00"))
                    if formatted_data_dict["NET_Premium"] == "0.00" or formatted_data_dict["NET_Premium"]==None:
                        formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict["net_premium_(a+b+c)_(tata)"])
                        if formatted_data_dict["NET_Premium"] == "0.00" or formatted_data_dict["NET_Premium"]==None:
                            formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("net_premium_(a+b+c+d)", "0.00"))
                            if formatted_data_dict["NET_Premium"] == "0.00" or formatted_data_dict["NET_Premium"]==None:
                                formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("what_is_the_net_premium_?", "0.00"))
        formatted_data_dict["Total"]=formatted_data_dict.get("total_policy_premium(tata)")
        if formatted_data_dict["Total"]==0.0 or formatted_data_dict["Total"]==None or formatted_data_dict["Total"]=="0.00":
            formatted_data_dict["Total"]=formatted_data_dict.get("premium_paid(tata)")
            if formatted_data_dict["Total"]==0.0 or formatted_data_dict["Total"]==None or formatted_data_dict["Total"]=="0.00":
                formatted_data_dict["Total"]=formatted_data_dict.get("total_policy_premium_(a+b)(sbi)")
        formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("policy_issued_on") or formatted_data_dict.get("policy_issued_on(yyyy-mm-dd)")
        if formatted_data_dict["Policy_Insurance_Date"] == None:
            formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict.get("invoice/issuance_date")
  
            if formatted_data_dict["Policy_Insurance_Date"] == None:
                formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict.get("invoice/issuance_date")
    
        # if formatted_data_dict["Total_TP_Premium"]=="0.00" or formatted_data_dict["Total_TP_Premium"]==None:
            # formatted_data_dict["Total_TP_Premium"]=formatted_data_dict.get("")
      
        formatted_data_dict["NET_Premium"] = (
                safe_float(formatted_data_dict["Total_OD_Premium"])
                + safe_float(formatted_data_dict.get("Add_On_covers", 0.00))
                +safe_float(formatted_data_dict["Total_TP_Premium"])
            )
        if formatted_data_dict["NET_Premium"] == 0.00 or formatted_data_dict["NET_Premium"] == None:
            formatted_data_dict["NET_Premium"] =safe_float(formatted_data_dict["Total_TP_Premium"]) +safe_float(formatted_data_dict["Total_OD_Premium"])
    
        if formatted_data_dict["Total_TP_Premium"] == 0.00 or formatted_data_dict["Total_TP_Premium"]=="0.00" or formatted_data_dict["Total_TP_Premium"]==None:
            formatted_data_dict["Total_TP_Premium"] = (
                safe_float(formatted_data_dict["NET_Premium"])
                - safe_float(formatted_data_dict["Total_OD_Premium"])
                - safe_float(formatted_data_dict.get("Add_On_covers", 0.00))
            )
        if formatted_data_dict.get("Address") is None:

            formatted_data_dict["Address"] = formatted_data_dict.get("address(tata)", "")
        if formatted_data_dict["Total_OD_Premium"] != 0.00 and (formatted_data_dict["Total_TP_Premium"] == "0.00"  or formatted_data_dict["Total_TP_Premium"]==None):
            if "TATA" in formatted_data_dict['Insurance_Company_Name']:
                if ( formatted_data_dict["Add_On_covers"] == "0.00" or formatted_data_dict["Add_On_covers"] is None or formatted_data_dict["Add_On_covers"] == 0.0 ):
                    formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict["net_premium_(a+b+c+d)(tata)"])
                else:
                    formatted_data_dict["NET_Premium"] = (formatted_data_dict["Total_OD_Premium"] + safe_float(formatted_data_dict.get("Add_On_covers", 0.00)))
            else:
                formatted_data_dict["NET_Premium"] = formatted_data_dict["Total_OD_Premium"]
        else:
            if formatted_data_dict["Total_OD_Premium"] == 0.00 or formatted_data_dict["Total_OD_Premium"] == "0.00" or formatted_data_dict["Total_OD_Premium"] == None:
                formatted_data_dict["Total_TP_Premium"] = formatted_data_dict["NET_Premium"]
                if formatted_data_dict["NET_Premium"]==0.00 or formatted_data_dict["NET_Premium"]==None:
                    formatted_data_dict["NET_Premium"]=formatted_data_dict["Total_TP_Premium"]

        
        if formatted_data_dict["Total_TP_Premium"] != "0.00" and formatted_data_dict["Total_TP_Premium"] is not None:
            formatted_data_dict["Basic_TP_Premium"] = safe_float(formatted_data_dict["Total_TP_Premium"]) - safe_float(
                formatted_data_dict["CPA"]
            )
            formatted_data_dict["Basic_TP_Premium"] = (nullify_negative(formatted_data_dict["Basic_TP_Premium"]))       
        if formatted_data_dict["NET_Premium"] == "0.00" or formatted_data_dict["NET_Premium"]==None:
            formatted_data_dict["NET_Premium"] = formatted_data_dict.get("what_is_the_net_premium_?")
            
    elif formatted_data_dict.get("Insurance_Company_Name") and "BAJAJ" in formatted_data_dict["Insurance_Company_Name"]:

        formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("policy_issued_on") or formatted_data_dict.get("policy_issued_on(yyyy-mm-dd)")
        formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("amount(inr)net_premium-(bajaj)", 0))
        if formatted_data_dict["NET_Premium"] == 0.00 or formatted_data_dict["NET_Premium"] is None:
            formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("total_premium_(excluding_goods_and_service_tax_(gst))_for_liability_and_od_coverages,_quoted_and_agreed_upon_is(amount)", 0))
            if formatted_data_dict["NET_Premium"] == 0.00 or formatted_data_dict["NET_Premium"] is None:
                formatted_data_dict["NET_Premium"] = formatted_data_dict.get("premium_for_liability_coverage,_quoted_and_agreed_upon(bajaj)") or formatted_data_dict.get("premium_for_liability_coverage,_quoted_and_agreed_upon")
        if formatted_data_dict["Total_OD_Premium"] == 0.00  or formatted_data_dict["Total_OD_Premium"] is None:
            formatted_data_dict["Total_TP_Premium"] =str( safe_float(formatted_data_dict["NET_Premium"]))
        else:
            formatted_data_dict["Total_TP_Premium"] =str( safe_float(formatted_data_dict["NET_Premium"])-safe_float(formatted_data_dict["Total_OD_Premium"]))
        formatted_data_dict["Total"] = safe_float(formatted_data_dict.get("final_premium_rs.(amount)", 0))
        if formatted_data_dict["Total"] == 0.00 or formatted_data_dict["Total"] is None:
            formatted_data_dict["Total"] = safe_float(formatted_data_dict.get("total_amount", 0))
            if formatted_data_dict["Total"] == 0.00 or formatted_data_dict["Total"] is None:
                formatted_data_dict["Total"] = safe_float(formatted_data_dict.get("premium_collection_details(amount)", 0)) or formatted_data_dict.get("final_premium_rs.(amount)",0)
        formatted_data_dict["CPA"] = safe_float(formatted_data_dict.get("compulsory_personal_accident_-si1500000_period_(amount)", 0.00))
        
        formatted_data_dict["GST_Amount"] =str(nullify_negative(safe_float(formatted_data_dict["Total"]) - safe_float(formatted_data_dict["NET_Premium"])))
        formatted_data_dict["Basic_TP_Premium"] = str(safe_float(formatted_data_dict["Total_TP_Premium"]) - safe_float(formatted_data_dict["CPA"]))
        
        if formatted_data_dict["CPA"] == 0.00 or formatted_data_dict["CPA"] is None:
            formatted_data_dict["CPA"] = safe_float(formatted_data_dict.get("compulsory_personal_accident_-si1500000_period_from_14/12/2024_to_13/12/2025", 0.00))
            if formatted_data_dict["CPA"] == 0.00 or formatted_data_dict["CPA"] is None:
                if "331" in text:
                    formatted_data_dict["CPA"] = safe_float("331.00")
        
        if (safe_float(formatted_data_dict.get("Total_OD_Premium", 0)) == 0.00 or formatted_data_dict.get("Total_OD_Premium") is None) and (formatted_data_dict["NET_Premium"] == 0.00 or formatted_data_dict["NET_Premium"] is None):
            
            formatted_data_dict["Total_TP_Premium"] =str( safe_float(formatted_data_dict["NET_Premium"])-safe_float(formatted_data_dict["GST_Amount"]))
            formatted_data_dict["Basic_TP_Premium"] = str(safe_float(formatted_data_dict["Total_TP_Premium"]) - safe_float(formatted_data_dict["CPA"]))
            formatted_data_dict["GST_Amount"] =str(nullify_negative(safe_float(formatted_data_dict["Total"]) - safe_float(formatted_data_dict["NET_Premium"])))
        else:
            formatted_data_dict["Total_TP_Premium"] = safe_float(formatted_data_dict.get("Total_TP_Premium", 0))
            formatted_data_dict["Basic_TP_Premium"] = str(safe_float(formatted_data_dict["Total_TP_Premium"]) - safe_float(formatted_data_dict["CPA"]))
            formatted_data_dict["GST_Amount"] =str(nullify_negative(safe_float(formatted_data_dict["Total"]) - safe_float(formatted_data_dict["NET_Premium"])))
            
    elif formatted_data_dict.get('Insurance_Company_Name') and "UNIVERSAL" in formatted_data_dict['Insurance_Company_Name']:
        formatted_data_dict["Policy_Insurance_Date"] = formatted_data_dict.get("invoice/issuance_date")
        formatted_data_dict["Insurance_Company_Name"]="UNIVERSAL SOMPO GENERAL INSURANCE COMPANY LIMITED"
        formatted_data_dict["NET_Premium"] = formatted_data_dict.get("taxable_premium", 0) or formatted_data_dict.get("total_package_premium_(i+ii)")
        if formatted_data_dict["NET_Premium"]=="0.00" or formatted_data_dict["NET_Premium"]==None:
            formatted_data_dict["NET_Premium"]=formatted_data_dict.get("net_premium(universal)")
            if formatted_data_dict["NET_Premium"]=="0.00" or formatted_data_dict["NET_Premium"]==None:
                formatted_data_dict["NET_Premium"]=formatted_data_dict.get("net_premium1")
                if formatted_data_dict["NET_Premium"]=="0.00" or formatted_data_dict["NET_Premium"]==None:
                    formatted_data_dict["NET_Premium"]=formatted_data_dict.get("what_is_the_total_package_premium(universal)")
        formatted_data_dict["Policy_Insurance_Date"]=formatted_data_dict.get("invoice/issuance_date")
        formatted_data_dict["Total_OD_Premium"]=formatted_data_dict.get("total_own_damage_premium(a)(universal)") 
        if formatted_data_dict["Total_OD_Premium"] == 0.00 or formatted_data_dict["Total_OD_Premium"] == "0.00" or formatted_data_dict["Total_OD_Premium"] == None:
            formatted_data_dict["Total_OD_Premium"]=formatted_data_dict.get("total_own_damage_premium(a)") 
            if formatted_data_dict["Total_OD_Premium"] == 0.00 or formatted_data_dict["Total_OD_Premium"] == "0.00" or formatted_data_dict["Total_OD_Premium"] == None:
                formatted_data_dict["Total_OD_Premium"] =formatted_data_dict.get("calculated_od_premium") 
                if formatted_data_dict["Total_OD_Premium"] == 0.00 or formatted_data_dict["Total_OD_Premium"] == "0.00" or formatted_data_dict["Total_OD_Premium"] == None:
                    formatted_data_dict["Total_OD_Premium"] =formatted_data_dict.get("own_damage_premium") 
                    if formatted_data_dict["Total_OD_Premium"] == 0.00 or formatted_data_dict["Total_OD_Premium"] == "0.00" or formatted_data_dict["Total_OD_Premium"] == None:
                        formatted_data_dict["Total_OD_Premium"] =formatted_data_dict.get("what_is_the_total_own_damage_premium(universal)") 
        if formatted_data_dict["Total_TP_Premium"] == 0.00 or formatted_data_dict["Total_TP_Premium"] == "0.00" or formatted_data_dict["Total_TP_Premium"] == None:
            formatted_data_dict["Total_TP_Premium"]=formatted_data_dict.get("tp_premium_or_total_liability_premium") 
            if formatted_data_dict["Total_TP_Premium"] == 0.00 or formatted_data_dict["Total_TP_Premium"] == "0.00" or formatted_data_dict["Total_TP_Premium"] == None:
                formatted_data_dict["Total_TP_Premium"] =formatted_data_dict.get("total_legal_liability_premium_or_total_liability_premium_(b)") 
                if formatted_data_dict["Total_TP_Premium"] == 0.00 or formatted_data_dict["Total_TP_Premium"] == "0.00" or formatted_data_dict["Total_TP_Premium"] == None:
                    formatted_data_dict["Total_TP_Premium"] =formatted_data_dict.get("what_is_the_total_libility__premium(universal)") 
            
                
        
            
    if formatted_data_dict.get("NET_Premium") == "0.00" or formatted_data_dict.get("NET_Premium") is None or formatted_data_dict.get("NET_Premium") == 0.00:
        formatted_data_dict["Total"] = formatted_data_dict.get("Total")

        if safe_float(formatted_data_dict.get("Total_OD_Premium")) == 0.00 or \
        formatted_data_dict.get("Total_OD_Premium") is None or \
        formatted_data_dict.get("Total_OD_Premium") == "0.00":
        
            formatted_data_dict["NET_Premium"] = formatted_data_dict.get("Total_TP_Premium")
            formatted_data_dict["Total_TP_Premium"] = formatted_data_dict.get("Total_TP_Premium")

        else:
            formatted_data_dict["NET_Premium"] = safe_float(formatted_data_dict.get("Total_TP_Premium")) + safe_float(formatted_data_dict.get("Total_OD_Premium"))
            formatted_data_dict["Total_TP_Premium"] = formatted_data_dict.get("Total_TP_Premium")

    formatted_data_dict["Total_TP_Premium"] = str(nullify_negative(formatted_data_dict["Total_TP_Premium"]))
    formatted_data_dict["NET_Premium"] = str(nullify_negative(formatted_data_dict["NET_Premium"]))
    formatted_data_dict["Basic_TP_Premium"]=safe_float(formatted_data_dict["Total_TP_Premium"])-safe_float(formatted_data_dict["CPA"])
    if formatted_data_dict.get("Total_OD_Premium") == 0.00 or formatted_data_dict.get("Total_OD_Premium") == "0.00" or formatted_data_dict.get("Total_OD_Premium") is None:
        formatted_data_dict["NET_Premium"] = formatted_data_dict.get("Total_TP_Premium")

    if formatted_data_dict.get("Total_TP_Premium") == 0.00 or formatted_data_dict.get("Total_TP_Premium") == "0.00" or formatted_data_dict.get("Total_TP_Premium") is None:
        formatted_data_dict["NET_Premium"] = formatted_data_dict.get("Total_OD_Premium")

    if formatted_data_dict.get("NET_Premium") == 0.00 or formatted_data_dict.get("NET_Premium") == "0.00" or formatted_data_dict.get("NET_Premium") is None:
        formatted_data_dict["NET_Premium"] = (
            safe_float(formatted_data_dict.get("Total_OD_Premium")) +
            safe_float(formatted_data_dict.get("Total_TP_Premium"))
        ) or formatted_data_dict.get("what_is_the_net_premium_?")

    def is_float(value):
        try:
            float(value)
            return True
        except ValueError:
            return False

    total = safe_float(formatted_data_dict["Total"])
    net_premium = safe_float(formatted_data_dict["NET_Premium"])
    gst_amount = 0.00

    if total != net_premium:
        gst_amount = total - net_premium
        if gst_amount == total or gst_amount == net_premium or net_premium == 0.00:
         
            fallback_net = formatted_data_dict.get("what_is_the_net_premium_?")
            if fallback_net:
                formatted_data_dict["NET_Premium"] = fallback_net
                net_premium = safe_float(fallback_net)
                gst_amount = total - net_premium    
    formatted_data_dict["GST_Amount"] = str(nullify_negative(gst_amount))

            
     
    
    for key in ["Total_TP_Premium", "NET_Premium", "Basic_TP_Premium", "GST_Amount","CPA","Basic_OD_Premium","Total_OD_Premium","Add_On_covers","Total"]:
        value = formatted_data_dict.get(key, None)  
        if value == "None":
            formatted_data_dict[key] = None
        elif value is not None:
            try:
                formatted_data_dict[key] = "{:.2f}".format(round(float(value), 2))
            except ValueError:
                formatted_data_dict[key] = None





    Two_Package_Category_Type = None
    Commercial_Package_Category_Type = None
    Car_Package_Category_Type = None
    type_of_vehicle = data_dict.get("type_of_vehicle", None)

    if type_of_vehicle is not None:
        Two_Package_Category_Type = extract_package_policy_type(text, type_of_vehicle)
        Commercial_Package_Category_Type = extract_package_policy_type1(text, type_of_vehicle,formatted_data_dict)
        Car_Package_Category_Type = extract_package_policy_type2(text, type_of_vehicle)
    if Two_Package_Category_Type:
        formatted_data_dict['Two_Package_Category_Type'] = Two_Package_Category_Type
    if Commercial_Package_Category_Type:
        formatted_data_dict['Commercial_Package_Category_Type'] = Commercial_Package_Category_Type
    if Car_Package_Category_Type:
        formatted_data_dict['Car_Package_Category_Type'] = Car_Package_Category_Type



    if text and 'vizza' in text.lower():
        formatted_data_dict['Vizza_name'] = ": VIZZA INSURANCE BROKING SERVICES PVT LTD"
    elif formatted_data_dict.get('Vizza_name', '') and 'vizza' in formatted_data_dict.get('Vizza_name', '').lower():
        formatted_data_dict['Vizza_code'] = formatted_data_dict.get('Vizza_code')
    else:
        formatted_data_dict['Vizza_code'] = None
        formatted_data_dict["Vizza_name"] = None




        
        
    



    phone_no = formatted_data_dict.get('Phone_no')
    if isinstance(phone_no, str) and ("*" in phone_no or "x" in phone_no or "X" in phone_no):
        formatted_data_dict['Phone_no'] = None
    else:
        formatted_data_dict['Phone_no'] = phone_no  
    email_id = formatted_data_dict.get('Email_id')
    if isinstance(email_id, str) and ("**" in email_id or "xx" in email_id or "XX" in email_id,"*" in email_id ):
        formatted_data_dict['Email_id'] = None
    elif email_id =="None":
        formatted_data_dict['Email_id'] = None
    elif email_id is not None and "*" in email_id:
        formatted_data_dict['Email_id'] = None
    else:
        formatted_data_dict['Email_id'] = email_id 
        

        
        
        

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
   
    # print(formatted_data_dict)
    key_order = [
        "Insurance_Company_Name",
        "Policy_No",
        "Policy_Insurance_Date",
        "Risk_Start_Date",
        "Risk_End_Date",
        "Policy_Status",
        "Customer_Name",
        "Address",
        "Phone_no",
        "Email_id",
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
        "Total_TP_Premium",
        "GST_Amount",
        "NET_Premium",
        "Total",
        "Vizza_code",
        "Vizza_name"
        
    ]


    if "RTO_location_city" not in formatted_data_dict or not formatted_data_dict["RTO_location_city"]:
        fallback_rto = formatted_data_dict.get("what_is_the_rto_location?")
        if fallback_rto:
            formatted_data_dict["RTO_location_city"] = fallback_rto
    if not formatted_data_dict.get("Have_you_registered_your_vehicle"):
        reg_no = formatted_data_dict.get("Registration_No")
        vehicle_no = formatted_data_dict.get("Vehicle_Number")

        if reg_no or vehicle_no:
            formatted_data_dict["Have_you_registered_your_vehicle"] = "Yes"
        else:
            formatted_data_dict["Have_you_registered_your_vehicle"] = "No"

    formatted_data_dict = {
    key: formatted_data_dict[key].replace(':', '').strip() if key in formatted_data_dict and isinstance(formatted_data_dict[key], str) else None
    for key in key_order
}   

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
# DigitalOcean Spaces Configuration
SPACE_NAME = "erpproject"
REGION = "blr1"
ACCESS_KEY = "DO00TNPMBFQ2XBAW6HNV"
SECRET_KEY = "rvpdnKx+a/LKCvR25vuIRzhTl4uA7jNGOe07tovsngw"
ENDPOINT_URL = "https://erpproject.blr1.digitaloceanspaces.com"
from django.conf import settings  # Assuming you're using Django settings



BATCH_SIZE = 10  # Process PDFs in batches of 10
DELAY_BETWEEN_FILES = 1  # 2-second delay between each file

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
  

    max_workers = os.cpu_count() * 4  # Optimized worker count

    output_folder = os.path.join(settings.MEDIA_ROOT, "motor_policy_files")
    os.makedirs(output_folder, exist_ok=True)
    
    output_filename = f"{len(pdf_files)}.xlsx"
    output_path = os.path.join(output_folder, output_filename)
    print()
    def process_file_with_retry(file_name, retries=5, initial_delay=5):
        """Process a single file with adaptive delay and retries for 429 errors."""
        delay = initial_delay
        for attempt in range(retries):
            try:
                result = process_pdf_task(file_name, base_url, person_code2, first_name, last_name, url1, system_prompt, user_prompt, filepath)
                return result  # Success
            except Exception as e:
                error_msg = str(e)
                if "429" in error_msg:
                    wait_time = delay + random.uniform(1, 3)  # Add jitter
                    print(f"⚠️ Rate limit hit for {file_name}. Retrying in {wait_time:.2f} seconds... (Attempt {attempt+1}/{retries})")
                    time.sleep(wait_time)
                    delay = min(delay * 2, 300)  # Exponential backoff
                else:
                    return {"status": "error", "file": file_name, "message": error_msg}
        return {"status": "failed", "file": file_name, "message": f"🚨 Failed after {retries} retries due to 429 errors."}

    def process_files_in_batches(files):
        """Process PDF files in batches with delay between each file."""
        local_results = []
        local_unable_read = []
        for i in range(0, len(files), BATCH_SIZE):
            batch = files[i:i + BATCH_SIZE]
            print(f"🔄 Processing batch {i // BATCH_SIZE + 1} ({len(batch)} files)...")

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_file = {executor.submit(process_file_with_retry, file): file for file in batch}
                
                for future in tqdm(as_completed(future_to_file), total=len(batch), desc="Processing PDFs", unit="file"):
                    file_name = future_to_file[future]
                    try:
                        result = future.result()
                        local_results.append(result)
                    except Exception as e:
                        local_results.append({"file_name": file_name, "status": "Failed", "error": str(e)})
                    
                    time.sleep(DELAY_BETWEEN_FILES) 
            
        return local_results


    results = process_files_in_batches(pdf_files)

    
    for result in results:
        file_name = result.get("file_name", "")
        status = json.loads(result.get("response_text", "{}")).get("message", "")
        policy_no = result.get("Policy_no", "")
        policy_no = policy_no.replace(" ", "").replace("-", "").replace("_", "")

        new_file_name = result.get("new_file_name", file_name)
        new_file_name = "_".join(file_name.split("_")[2:])
        if not isinstance(file_name, str):  
            file_name = "Unknown_File"

        if status == "Policy .No already exists!":
            already_exit_1.append(new_file_name)
            already_exit.append((new_file_name, status, policy_no))
            policy_map[new_file_name] = policy_no 

        elif status == "Insurance Company Not Authorized":
            comp_exit.append(new_file_name)
            comp_exit1.append((new_file_name, status, ""))
        elif status == "File Data Not Extracted":
            not_extract.append(new_file_name)
            not_extract1.append((new_file_name, status, ""))
        elif status == "We cannot allow this policy. Please contact the MIS team":
            mis_pdf.append(new_file_name)
            mis_pdf1.append((new_file_name, status, ""))
            
        elif status == "Vehicle No already exists!":
            vechile_exit.append(new_file_name)
            vechile_exit1.append((new_file_name, status, policy_no))
            
        elif status == "Broking code missing":
            no_code.append(new_file_name)
            no_code1.append((new_file_name, status, ""))
        elif status == "Motor Datasheet Added successfully!":
            success.append((new_file_name, status, policy_no))
            success1.append(new_file_name)
            policy_map[new_file_name] = policy_no 

        elif status == "The PDF file is invalid and cannot be processed.":
            invalid_pdf.append(new_file_name)
            invalid_pdf1.append((new_file_name, status, ""))
        elif status in ["Unable to read the PDF document.", "Unable To Read The Files"]:
            unable_read.append(file_name)
            unable_read1.append((new_file_name, status, ""))
        else:
            Error.append(new_file_name)
            Error1.append((new_file_name, status, ""))
    all_results = already_exit + comp_exit1 + not_extract1+vechile_exit1 + no_code1 + success + Error1 + unable_read1 + invalid_pdf1+mis_pdf1
    df = pd.DataFrame(all_results, columns=["File Name", "Status", "Policy No"])
    # df["Team Details"] = ""
    df["Employee Code"] = ""
    df["Partner Code"] = ""
    df["File Name"] = ["_".join(file.split("_")[2:]) if len(file.split("_")) > 2 else file for file in df["File Name"]]
    df_success1 = df[df["Status"] == "Motor Datasheet Added successfully!"].drop(columns=["File Name","Status"], errors="ignore")
    df_success = df[df["Status"] == "Motor Datasheet Added successfully!"]
    df_others = df[df["Status"] != "Motor Datasheet Added successfully!"]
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
        "Motor Datasheet Added successfully!": success1,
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


model = genai.GenerativeModel("gemini-1.5-flash")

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

def extract_text_from_pdf(pdf_content):
    """Extract text from a PDF content using pdfplumber, PyPDF2, and PyMuPDF, and combine the results."""
    combined_text = ""
    combined_text2=""
    if isinstance(pdf_content, str):
        try:
            with open(pdf_content, 'rb') as f:
                pdf_content = f.read()  
        except Exception as e:
            
            return f"Unable to read the PDF file"  

    pdf_stream = BytesIO(pdf_content)
    text_pdfplumber = ""
    try:
        with pdfplumber.open(pdf_stream) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                text_pdfplumber += page_text
    except Exception as e:
        combined_text2=upload_pdf_to_gemini(pdf_content)
        
    text_pypdf2 = ""
    try:
        pdf_stream.seek(0)  
        reader = PyPDF2.PdfReader(pdf_stream)
        for page in reader.pages:
            page_text = page.extract_text() or ""
            text_pypdf2 += page_text
    except Exception as e:
        print("Unable to read the PDF file")

    text_pymupdf = ""
    try:
        pdf_stream.seek(0) 
        with fitz.open(stream=pdf_stream, filetype="pdf") as doc:
            for page in doc:
                page_text = page.get_text() or ""
                text_pymupdf += page_text
    except Exception as e:
        print("Unable to read the PDF file")
    combined_text =text_pymupdf.strip() +text_pdfplumber.strip() + text_pymupdf.strip() + text_pypdf2.strip()+text_pdfplumber.strip()+combined_text2
    combined_text = combined_text.replace('\n', ' ')
    combined_text = combined_text.replace('\r\n', ' ')
    combined_text = combined_text.replace('\r', ' ')  
    import re
    combined_text = re.sub(r'\s+', ' ', combined_text) 
    if "GO DIGIT GENERAl" in combined_text.upper() or "U66010PN2016PLC167410" in combined_text :
        combined_text1=upload_pdf_to_gemini(pdf_content)
        return combined_text1
    if "BAJAJ ALLIANZ" in combined_text.upper() or "U66010PN2000PLC015329" in combined_text :
        combined_text1=upload_pdf_to_gemini(pdf_content)
        return combined_text1+combined_text
    # if "SBI" in combined_text.upper() or "0061736" in combined_text :
    #     combined_text1=upload_pdf_to_gemini(pdf_content)
        # print(combined_text1)
        # return combined_text1+combined_text
    if not combined_text or len(combined_text) <=500:
        combined_text=upload_pdf_to_gemini(pdf_content)
        return combined_text

    return combined_text


def download_and_process_pdf(url):
    """Download and process a single PDF file."""
    try:
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            pdf_content = response.content
            extracted_text = extract_text_from_pdf(pdf_content)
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
            extracted_text = extract_text_from_pdf(pdf_content)
            if not extracted_text:
                raise ValueError("Failed to extract text from the PDF.")
            output = process_text(extracted_text, system_prompt, user_prompt)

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

def background_pdf_processing(data):
    """Handle PDF uploads and processing."""
    # Validate input
    if "file" not in data or "url" not in data:
        return Response({"error": "No file or URL provided."}, status=status.HTTP_400_BAD_REQUEST)

    pdf_files = data["file"].split(",") 

    person_code2 = data["person_code"]  
    first_name = data["first_name"]
    last_name = data["last_name"]
    url1 = data["url"]
    filepath = data["bucket_file_path"]
    # employee_type=request.data['employee_type']
    # detail_emp_code=request.data['detail_emp_code']
    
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
        with open("system_prompt.txt", "r", encoding="utf-8") as system_prompt1:
            system_prompt = system_prompt1.read()

        with open("user_prompt.txt", "r", encoding="utf-8") as user_prompt1:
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

        response = requests.get(url)
        if response.status_code != 200:
            results.append({"file_name": url, "status": "Failed", "error": "Failed to download PDF."})
        pdf_content = response.content
        text = extract_text_from_pdf(pdf_content)
        with open("system_prompt.txt", "r", encoding="utf-8") as system_prompt1:
            system_prompt = system_prompt1.read()

        with open("user_prompt.txt", "r", encoding="utf-8") as user_prompt1:
            user_prompt = user_prompt1.read()

        try:
            try:
                output = process_text(text, system_prompt, user_prompt)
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
                return Response(output) 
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
        
        
       
        # threading.Thread(target=background_pdf_processing, args=(data,)).start()
        # return Response({'message': 'Upload started, processing in background.'}, status=status.HTTP_202_ACCEPTED)
      
        
        
        
        if data['url']=="live":
            threading.Thread(target=background_pdf_processing, args=(data,)).start()
            return Response({'message': 'Upload started, processing in background.'}, status=status.HTTP_202_ACCEPTED)
        else:
            return background_pdf_processing(data)