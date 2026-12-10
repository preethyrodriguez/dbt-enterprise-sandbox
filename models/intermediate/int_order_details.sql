with orders as (
    select * from {{ ref('stg_orders') }}
),
customers as (
    select * from {{ ref('stg_customers') }}
),
products as (
    select * from {{ ref('stg_products') }}
),
payments as (
    select * from {{ ref('stg_payments') }}
)

select
    o.order_id,
    o.customer_id,
    o.product_id,
    c.city,
    p.product_name,
    p.category,
    o.quantity,
    p.unit_price,
    o.order_date,
    o.order_status,
    pay.payment_status,
    pay.payment_method,
    o.quantity * p.unit_price as gross_amount,
    pay.payment_amount,
    case
        when pay.payment_status in (
            'SUCCESS',
            'PARTIALLY_REFUNDED'
        )
            then pay.payment_amount
        else 0
    end as net_revenue
from orders o
left join customers c
    on o.customer_id = c.customer_id
left join products p
    on o.product_id = p.product_id
left join payments pay
    on o.order_id = pay.order_id
