select
    payment_id,
    order_id,
    payment_amount,
    payment_method,
    upper(payment_status) as payment_status,
    payment_date
from {{ source('ecommerce', 'payments') }}
