{% macro generate_database_name(custom_database_name=none, node=none) -%}
    {%- if target.name == 'ci' -%}
        {%- set prefix = 'CI' -%}
    {%- elif target.name in ['prod', 'prod_sandbox'] -%}
        {%- set prefix = 'PROD' -%}
    {%- else -%}
        {%- set prefix = 'DEV' -%}
    {%- endif -%}

    {%- if custom_database_name is none -%}
        {{ target.database }}
    {%- else -%}
        {{ prefix }}_{{ custom_database_name | trim | upper }}
    {%- endif -%}
{%- endmacro %}
