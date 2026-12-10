select
    order_id,
    customer_id,
    product_id,
    quantity,
    order_date,
    upper(order_status) as order_status
from {{ source('ecommerce', 'orders') }}
