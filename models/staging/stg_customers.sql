select
    customer_id,
    trim(customer_name) as customer_name,
    lower(email) as email,
    phone,
    coalesce(city, 'UNKNOWN') as city,
    created_date
from {{ source('ecommerce', 'customers') }}
