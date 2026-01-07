from django.db import models
# class Login(models.Model):
#     username = models.CharField(max_length=150, unique=True)
#     password = models.CharField(max_length=128)

#     def __str__(self):
#         return self.username

class Login(models.Model):
    username = models.CharField(max_length=65)
    password = models.CharField(max_length=128) 

    # def save(self, *args, **kwargs):
    #     self.password = make_password(self.password)
    #     super().save(*args, **kwargs)

    def __str__(self):
        return self.username
class MotorPolicy(models.Model):
    customer_id = models.IntegerField(null=True, blank=True)
    insurer_name = models.CharField(max_length=255, null=True, blank=True)
    plan_name  = models.CharField(max_length=255, null=True, blank=True)
    sub_plan_name   = models.CharField(max_length=255, null=True, blank=True)
    policy_no = models.CharField(max_length=255, null=True, blank=True)
    application_no = models.CharField(max_length=255, null=True, blank=True)
    issuance_date  = models.DateField(null=True, blank=True)
    risk_start_date   = models.DateField(null=True, blank=True)
    risk_end_date    = models.DateField(null=True, blank=True)
    policy_status = models.CharField(max_length=255, null=True, blank=True)
    customer_name  = models.CharField(max_length=255, null=True, blank=True)
    vehicle_no = models.CharField(max_length=255, null=True, blank=True)
    gross_od = models.CharField(max_length=255, null=True, blank=True)
    net_premium = models.CharField(max_length=255, null=True, blank=True)
    gross_tp = models.CharField(max_length=255, null=True, blank=True)
    gst = models.CharField(max_length=255, null=True, blank=True)
    sum_assured = models.CharField(max_length=255, null=True, blank=True)
    receivable = models.CharField(max_length=255, null=True, blank=True)
    payable = models.CharField(max_length=255, null=True, blank=True)
    receivable_category = models.CharField(max_length=255, null=True, blank=True)
    payable_amt = models.CharField(max_length=255, null=True, blank=True)
    receivable_amt = models.CharField(max_length=255, null=True, blank=True)
    payable2 = models.CharField(max_length=255, null=True, blank=True)
    receivable_category2 = models.CharField(max_length=255, null=True, blank=True)
    payable_amt2  = models.CharField(max_length=255, null=True, blank=True)
    od_receivable   = models.CharField(max_length=255, null=True, blank=True)
    od_receivable_amt    = models.CharField(max_length=255, null=True, blank=True)
    tp_receivable  = models.CharField(max_length=255, null=True, blank=True)
    tp_receivable_amt = models.CharField(max_length=255, null=True, blank=True)
    od_payable = models.CharField(max_length=255, null=True, blank=True)
    od_payable_amt = models.CharField(max_length=255, null=True, blank=True)
    tp_payable  = models.CharField(max_length=255, null=True, blank=True)
    tp_payable_amt = models.CharField(max_length=255, null=True, blank=True)
    cut_pay = models.CharField(max_length=255, null=True, blank=True)
    payout2 = models.CharField(max_length=255, null=True, blank=True)
    od_payable2 = models.CharField(max_length=255, null=True, blank=True)
    od_payable_amt2 = models.CharField(max_length=255, null=True, blank=True)
    tp_payable2 = models.CharField(max_length=255, null=True, blank=True)
    tp_payable_amt2  = models.CharField(max_length=255, null=True, blank=True)
    
       
    class Meta:
        db_table = 'motor_policy'
        managed = False  # Prevent Django from creating/deleting this table




# Create your models here
class InsuredVechicleDetails(models.Model):
    motor_policy_id = models.ForeignKey(MotorPolicy, on_delete=models.CASCADE)

    registration_no = models.CharField(max_length=100)
    model_no = models.CharField(max_length=100)
    engine_no = models.CharField(max_length=100)
    chasis_no = models.CharField(max_length=100)
    body_type = models.CharField(max_length=255)
    rto_location = models.CharField(max_length=255)
    hypothecation_lease = models.CharField(max_length=100)
    mfg_month = models.CharField(max_length=100)
    motor_hp = models.CharField(max_length=100)
    seating_capacity = models.CharField(max_length=100)
    total_idv = models.CharField(max_length=100)
    variant = models.CharField(max_length=100)
    vehicle_no = models.CharField(max_length=255)
    fuel_type = models.CharField(max_length=255)
    gvw = models.CharField(max_length=100)
    registered_your_vehicle = models.CharField(max_length=100)
    manufacture_month = models.CharField(max_length=100)
    type_of_vehicle_category = models.CharField(max_length=255)
    two_wheeler_category = models.CharField(max_length=255)
    two_wheeler_package = models.CharField(max_length=255)
    private_car_package = models.CharField(max_length=255)
    pvt_car_fuel_type = models.CharField(max_length=255)
    commercial_package_type = models.CharField(max_length=255)
    comm_vehicle_type = models.CharField(max_length=255)
    comm_vehicle_gccv_type = models.CharField(max_length=255)
    comm_gccv_miscellanease = models.CharField(max_length=255)
    comm_pccv_vehicle_type = models.CharField(max_length=255)
    comm_pccv_fuel_type = models.CharField(max_length=255)
    comm_pccv_sub_fuel_type = models.CharField(max_length=255)
    vehicle_remarks = models.CharField(max_length=255)
    age_of_vehicle = models.CharField(max_length=255)
    pvt_car_package_category = models.CharField(max_length=255)
    comm_pccv_seat_capacity = models.CharField(max_length=255)
    comm_pccv_vehicle = models.CharField(max_length=255)
    vehicle_mapping = models.CharField(max_length=255)
    comm_pkg_mapping = models.CharField(max_length=255)
    two_wheeler_map = models.CharField(max_length=255)
    pvt_car_map = models.CharField(max_length=255)
    others_gvw = models.CharField(max_length=255)
    pccv_seating_capacity = models.CharField(max_length=255)
    pvt_car_cc = models.CharField(max_length=255)
    discount = models.CharField(max_length=255)
    claimed_ncb = models.CharField(max_length=255)
    cpa = models.CharField(max_length=255)
    make = models.CharField(max_length=255)
    model = models.CharField(max_length=255)
    motor_cc = models.CharField(max_length=255)
    others_make = models.CharField(max_length=255)
    others_model = models.CharField(max_length=255)
    ncb = models.CharField(max_length=255)
    gvw_blk_val = models.CharField(max_length=255)
    pvt_car_sub_fuel_type = models.CharField(max_length=255)

   
    class Meta:
        db_table = 'insured_vechicle_details'
        managed = False  # Prevent Django from creating/deleting this table

# api/models.py

from django.db import models

class ExtractedData(models.Model):
    insurance_company_name = models.CharField(max_length=255)
    policy_no = models.CharField(max_length=50)
    policy_insurance_date = models.DateField(null=True, blank=True)
    risk_start_date = models.DateField(null=True, blank=True)
    risk_end_date = models.DateField(null=True, blank=True)
    policy_status = models.CharField(max_length=255)
    customer_name = models.CharField(max_length=255)
    registration_no = models.CharField(max_length=50)
    engine_no = models.CharField(max_length=255)
    chassis_no = models.CharField(max_length=255)
    year_of_manufacture = models.IntegerField(null=True, blank=True)
    month_of_manufacture = models.IntegerField(null=True, blank=True)
    age_of_vehicle = models.IntegerField(null=True, blank=True)
    type_of_vehicle = models.CharField(max_length=255)
    make = models.CharField(max_length=255)
    model = models.CharField(max_length=255)
    basic_od_premium = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    total_od_premium = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    tp_premium = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    net_premium = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    gst_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    total = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        verbose_name = "Extracted Data"
        verbose_name_plural = "Extracted Data"
        ordering = ['-policy_insurance_date']  # Order by policy insurance date descending by default

    def __str__(self):
        return f"{self.policy_no} - {self.insurance_company_name}"
