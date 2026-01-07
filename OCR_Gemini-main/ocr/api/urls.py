# # urls.py in your_app
# from django.urls import path
# from .views import api_signin, upload_pdf

# urlpatterns = [
#     path('api/signin/', api_signin, name='api_signin'),
#     path('api/upload/', upload_pdf, name='upload_pdf'),
# ]


# api/urls.py

# api/urls.py
# from django.urls import path
# from .views import api_signin, login_page,upload_pdf,success,api_upload_pdf

# urlpatterns = [
#     path('login/', login_page, name='login_page'),  # URL for the login page
#     path('api_signin/', api_signin, name='api_signin'),
#     path('upload_pdf/', upload_pdf, name='upload_pdf'),  # Added this route
#     path('api_upload_pdf/', api_upload_pdf, name='api_upload_pdf'),
#     path('success/', success, name='success'),  # Ensure this route exists  # URL for the sign-in API
#     # Other URL patterns...
# ]
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
# from .views import api_signin, api_upload_pdf, upload_pdf,success
from .views import  api_upload_pdf
urlpatterns = [
    # path('signin/', api_signin, name='api_signin'),
    path('motor_policy_upload/', api_upload_pdf, name='api_upload_pdf'),
    # path('', api_upload_pdf, name='api_upload_pdf'),
    # path('upload_pdf/', upload_pdf, name='upload_pdf'),
    # path('login/', api_signin, name='login'), 
    # path('success/', success, name='success'),# Add this line for the login page
]

    
