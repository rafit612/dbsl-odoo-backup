from odoo import models, fields, api

class CrmCityMapping(models.Model):
    _name = 'crm.city.mapping'
    _description = 'CRM City Mapping'
    _rec_name = 'input_city'

    input_city = fields.Char(string='Input City (Typo/Variant)', required=True, help="The city name as entered in the lead (e.g., 'dheka'). Case insensitive.")
    district_id = fields.Selection([
        ('Dhaka', 'Dhaka'), ('Faridpur', 'Faridpur'), ('Gazipur', 'Gazipur'), ('Gopalganj', 'Gopalganj'), 
        ('Kishoreganj', 'Kishoreganj'), ('Madaripur', 'Madaripur'), ('Manikganj', 'Manikganj'), ('Munshiganj', 'Munshiganj'), 
        ('Narayanganj', 'Narayanganj'), ('Narsingdi', 'Narsingdi'), ('Rajbari', 'Rajbari'), ('Shariatpur', 'Shariatpur'), ('Tangail', 'Tangail'),
        ('Chattogram', 'Chattogram'), ('Bandarban', 'Bandarban'), ('Brahmanbaria', 'Brahmanbaria'), ('Chandpur', 'Chandpur'), 
        ('Cumilla', 'Cumilla'), ("Cox's Bazar", "Cox's Bazar"), ('Feni', 'Feni'), ('Khagrachhari', 'Khagrachhari'), 
        ('Lakshmipur', 'Lakshmipur'), ('Noakhali', 'Noakhali'), ('Rangamati', 'Rangamati'),
        ('Rajshahi', 'Rajshahi'), ('Bogura', 'Bogura'), ('Joypurhat', 'Joypurhat'), ('Naogaon', 'Naogaon'), 
        ('Natore', 'Natore'), ('Chapainawabganj', 'Chapainawabganj'), ('Pabna', 'Pabna'), ('Sirajganj', 'Sirajganj'),
        ('Khulna', 'Khulna'), ('Bagerhat', 'Bagerhat'), ('Chuadanga', 'Chuadanga'), ('Jashore', 'Jashore'), 
        ('Jhenaidah', 'Jhenaidah'), ('Kushtia', 'Kushtia'), ('Magura', 'Magura'), ('Meherpur', 'Meherpur'), 
        ('Narail', 'Narail'), ('Satkhira', 'Satkhira'),
        ('Barishal', 'Barishal'), ('Barguna', 'Barguna'), ('Bhola', 'Bhola'), ('Jhalokati', 'Jhalokati'), 
        ('Patuakhali', 'Patuakhali'), ('Pirojpur', 'Pirojpur'),
        ('Sylhet', 'Sylhet'), ('Habiganj', 'Habiganj'), ('Moulvibazar', 'Moulvibazar'), ('Sunamganj', 'Sunamganj'),
        ('Rangpur', 'Rangpur'), ('Dinajpur', 'Dinajpur'), ('Gaibandha', 'Gaibandha'), ('Kurigram', 'Kurigram'), 
        ('Lalmonirhat', 'Lalmonirhat'), ('Nilphamari', 'Nilphamari'), ('Panchagarh', 'Panchagarh'), ('Thakurgaon', 'Thakurgaon'),
        ('Mymensingh', 'Mymensingh'), ('Jamalpur', 'Jamalpur'), ('Netrokona', 'Netrokona'), ('Sherpur', 'Sherpur')
    ], string='Correct District', required=True, help="The correct district to map to.")
    
    _input_city_uniq = models.Constraint(
        'unique (input_city)',
        'The input city must be unique!',
    )
