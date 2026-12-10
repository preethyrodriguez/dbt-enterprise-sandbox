select
    order_id,
    customer_id,
    product_id,
    city,
    category,
    quantity,
    order_date,
    order_status,
    payment_status,
    gross_amount,
    payment_amount,
    net_revenue
from {{ ref('int_order_details') }}
