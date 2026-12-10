select
    order_date,
    count(*) as total_orders,
    sum(quantity) as total_units,
    sum(gross_amount) as gross_revenue,
    sum(net_revenue) as net_revenue
from {{ ref('fct_orders') }}
group by order_date
