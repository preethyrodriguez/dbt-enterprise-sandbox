with customers as (
    select * from {{ ref('stg_customers') }}
),
orders as (
    select
        customer_id,
        count(*) as total_orders,
        sum(net_revenue) as lifetime_revenue
    from {{ ref('int_order_details') }}
    group by customer_id
)

select
    c.customer_id,
    c.customer_name,
    c.city,
    c.created_date,
    coalesce(o.total_orders, 0) as total_orders,
    coalesce(o.lifetime_revenue, 0) as lifetime_revenue
from customers c
left join orders o
    on c.customer_id = o.customer_id
