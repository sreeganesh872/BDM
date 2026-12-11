"""NYC Parking Violations — Streamlit final project dashboard.

Requires CSV exports from notebook Cell 15; no raw ticket/plate data loaded.
Run: streamlit run dashboard_app.py
"""
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st
import json
import plotly.express as px

st.set_page_config(page_title='NYC Violation Insights | FY2025–FY2026', page_icon='🚦', layout='wide')
DEFAULT = Path.home() / 'NYC_Parking_Project' / 'outputs' / 'final' / 'dashboard_data'
DATA_DIR = Path(st.sidebar.text_input('Gold CSV folder', str(DEFAULT))).expanduser()
REQUIRED = ['year_summary', 'date_quality', 'violation_types', 'enforcement_groups',
            'monthly', 'weekday', 'weekday_hour', 'time_quality', 'borough',
            'location_quality', 'street_hotspots_top', 'persistent_hotspots_top',
            'yoy_violation_types', 'yoy_borough']

@st.cache_data(show_spinner=False)
def read_table(folder: str, name: str) -> pd.DataFrame:
    f = Path(folder) / f'{name}.csv'
    return pd.read_csv(f)

missing = [key for key in REQUIRED if not (DATA_DIR / f'{key}.csv').exists()]
if missing:
    st.error('Run the final notebook through Cell 15 first. The following Gold CSV exports are missing: ' + ', '.join(missing))
    st.code(str(DATA_DIR))
    st.stop()

data = {key: read_table(str(DATA_DIR), key) for key in REQUIRED}
for key, df in data.items():
    if 'source_fiscal_year' in df.columns:
        df['source_fiscal_year'] = pd.to_numeric(df['source_fiscal_year'], errors='coerce').astype('Int64')
        df['source_fiscal_year'] = pd.to_numeric(df['source_fiscal_year'], errors='coerce').astype('Int64')
        df['year_label'] = 'FY' + df['source_fiscal_year'].astype(str)

st.title('NYC Parking & Camera Violation Insights')
st.caption('FY2025 vs FY2026 • Official NYC issuance records • Python / PySpark Bronze–Silver–Gold pipeline')

selected_years = st.sidebar.multiselect('Fiscal year', [2025, 2026], default=[2025, 2026])
if not selected_years:
    st.warning('Select at least one fiscal year.'); st.stop()
groups = sorted(data['enforcement_groups']['enforcement_group'].dropna().unique().tolist())
selected_groups = st.sidebar.multiselect('Issuance category', groups, default=groups)
if not selected_groups:
    st.warning('Select at least one category.'); st.stop()
st.sidebar.caption('Confirmed camera codes: 7 (red light) and 36 (school-zone speed). Other issuance may include cameras; it is not exclusively parking.')

def scope(name, *, group=True):
    d = data[name].copy()
    if 'source_fiscal_year' in d.columns:
        d = d[d.source_fiscal_year.isin(selected_years)]
    if group and 'enforcement_group' in d.columns:
        d = d[d.enforcement_group.isin(selected_groups)]
    return d

# Compare counts from the same filtered group proportions; year_summary is unfiltered.
filtered_summary = scope('enforcement_groups')
filtered_counts = filtered_summary.groupby('source_fiscal_year', as_index=False)['tickets'].sum()
count_map = filtered_counts.set_index('source_fiscal_year')['tickets'].to_dict()
cols = st.columns(3)
cols[0].metric('FY2025 tickets in selection', f"{int(count_map.get(2025,0)):,}")
cols[1].metric('FY2026 tickets in selection', f"{int(count_map.get(2026,0)):,}")
a, b = count_map.get(2025), count_map.get(2026)
cols[2].metric('FY2026 vs FY2025', f'{(b/a - 1)*100:+.1f}%' if a and b is not None and 2025 in selected_years and 2026 in selected_years else 'N/A')

overview, trends, geographic, data_quality, methodology = st.tabs([
    'Overview', 'Time patterns', 'Location hotspots', 'Data quality', 'Methods & limitations'])

with overview:
    st.subheader('Issued citations by fiscal year and enforcement category')
    e = scope('enforcement_groups')
    if not e.empty:
        fig = px.bar(e, x='year_label', y='tickets', color='enforcement_group', barmode='group',
                     labels={'source_fiscal_year':'Fiscal year','tickets':'Issued citations','enforcement_group':'Category'})
        fig.update_xaxes(type='category')
        st.plotly_chart(fig, use_container_width=True)
    st.subheader('Violation categories — Top 15 in current selection')
    violation = scope('violation_types')
    if not violation.empty:
        v = violation.groupby(['violation_code_clean','violation_description'], dropna=False, as_index=False)['tickets'].sum()
        v['label'] = v['violation_code_clean'].astype('string') + ' — ' + v['violation_description'].fillna('Unknown')
        v = v.nlargest(15,'tickets').sort_values('tickets')
        st.plotly_chart(px.bar(v,x='tickets',y='label',orientation='h',labels={'tickets':'Tickets','label':'Violation'}),use_container_width=True)
        st.dataframe(v[['label','tickets']].sort_values('tickets',ascending=False),hide_index=True,use_container_width=True)

with trends:
    st.subheader('Monthly citation pattern aligned by fiscal month')
    m = scope('monthly')
    if not m.empty:
        m = m.groupby(['source_fiscal_year','fiscal_month_index'],as_index=False)['tickets'].sum()
        m['year_label'] = 'FY' + m['source_fiscal_year'].astype(str)
        order=['Jul','Aug','Sep','Oct','Nov','Dec','Jan','Feb','Mar','Apr','May','Jun']
        m['fiscal_month'] = m['fiscal_month_index'].astype(int).map(lambda i:order[i-1])
        st.plotly_chart(px.line(m,x='fiscal_month',y='tickets',color='year_label',markers=True,
              category_orders={'fiscal_month':order}, labels={'tickets':'Issued citations','fiscal_month':'Fiscal month','source_fiscal_year':'FY'}),
              use_container_width=True)
    st.subheader('Weekday distribution')
    w = scope('weekday')
    if not w.empty:
        w = w.groupby(['source_fiscal_year','weekday_name','weekday_num'],as_index=False)['tickets'].sum()
        w['year_label'] = 'FY' + w['source_fiscal_year'].astype(str)
        weekday_order=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday']
        st.plotly_chart(px.bar(w,x='weekday_name',y='tickets',color='year_label',barmode='group',
              category_orders={'weekday_name':weekday_order},labels={'tickets':'Issued citations','weekday_name':'Weekday'}),use_container_width=True)
    st.subheader('Hour-by-weekday heatmap')
    st.caption('Only records with valid fiscal dates AND parseable violation times are included. This is not a random sample.')
    h=scope('weekday_hour')
    if not h.empty:
        years_selected = st.selectbox('Heatmap fiscal year',selected_years,index=len(selected_years)-1)
        h=h[h.source_fiscal_year==years_selected].groupby(['weekday_name','time_hour'],as_index=False)['tickets'].sum()
        pivot=h.pivot(index='weekday_name',columns='time_hour',values='tickets').fillna(0)
        day_order=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday']
        pivot=pivot.reindex(day_order,fill_value=0).reindex(range(24),axis=1,fill_value=0)
        st.plotly_chart(px.imshow(pivot,aspect='auto',labels={'x':'Hour of day','y':'Weekday','color':'Tickets'},
                            color_continuous_scale='Blues'),use_container_width=True)
    tq=scope('time_quality',group=False)
    if not tq.empty: st.dataframe(tq,hide_index=True,use_container_width=True)

with geographic:
    st.subheader("NYC Citation Hotspot Map")

    st.caption(
        "Borough-level citation distribution based on "
        "reported location fields. Darker boroughs "
        "represent higher citation counts."
    )

    # Uses existing fiscal-year and category filters
    map_df = scope("borough")

    if not map_df.empty:

        # Aggregate citations for selected years/categories
        map_df = (
            map_df.groupby(
                "borough_clean", as_index=False
            )["tickets"].sum()
        )

        # Exclude uncertain boroughs from geographic map
        known_boroughs = [
            "Manhattan",
            "Brooklyn",
            "Queens",
            "Bronx",
            "Staten Island"
        ]

        unknown_count = map_df.loc[
            map_df["borough_clean"] == "Unknown",
            "tickets"
        ].sum()

        map_df = map_df[
            map_df["borough_clean"].isin(known_boroughs)
        ].copy()

        # Use official NYC boundary GeoJSON
        boundary_file = (
            DATA_DIR / "nyc_borough_boundaries.geojson"
        )

        if boundary_file.exists():

            with open(boundary_file) as f:
                geojson = json.load(f)

            fig = px.choropleth_map(
                map_df,
                geojson=geojson,
                locations="borough_clean",
                featureidkey="properties.boroname",
                color="tickets",
                hover_name="borough_clean",
                hover_data={"tickets": ":,"},
                color_continuous_scale="Blues",
                map_style="carto-positron",
                center={"lat": 40.7128, "lon": -73.94},
                zoom=9.2,
                opacity=0.75,
                labels={"tickets": "Issued citations"},
                title="NYC Citations by Borough"
            )

            fig.update_layout(
                height=550,
                margin=dict(l=0, r=0, t=45, b=0)
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

            st.caption(
                f"Unknown-borough citations excluded "
                f"from map: {int(unknown_count):,}. "
                "Locations are aggregated by borough, "
                "not individual ticket coordinates."
            )

        else:
            st.warning(
                "NYC borough boundaries file not found. "
                "Run the map preparation cell in Jupyter first."
            )
    st.subheader('Reported borough distribution')
    st.caption('Unknown borough retained separately. This is ticket volume, not tickets per driver, resident, mile, or parking space.')
    b=scope('borough')
    if not b.empty:
        b=b.groupby(['source_fiscal_year','borough_clean'],as_index=False)['tickets'].sum()
        b['year_label'] = 'FY' + b['source_fiscal_year'].astype(str)
        st.plotly_chart(px.bar(b,x='borough_clean',y='tickets',color='year_label',barmode='group',
                     labels={'borough_clean':'Reported borough','tickets':'Tickets'}),use_container_width=True)
    st.subheader('Top reported street/precinct location labels')
    s=scope('street_hotspots_top')
    if not s.empty:
        boroughs=sorted(s.borough_clean.dropna().unique())
        chosen=st.selectbox('Borough filter', ['All']+boroughs)
        if chosen!='All':s=s[s.borough_clean==chosen]
        selected_mode=st.radio('Street views',['Top counts in selection','Persistent locations across both years'],horizontal=True)
        if selected_mode=='Top counts in selection':
            s=s.groupby(['borough_clean','precinct_clean','street_normalized'],as_index=False)['tickets'].sum()
            s['place']=s['borough_clean']+' / P'+s['precinct_clean'].astype(int).astype(str)+' / '+s['street_normalized']
            s=s.nlargest(15,'tickets').sort_values('tickets')
            st.plotly_chart(px.bar(s,x='tickets',y='place',orientation='h',labels={'place':'Reported location'}),use_container_width=True)
            st.dataframe(s.sort_values('tickets',ascending=False),hide_index=True,use_container_width=True)
        else:
            p=data['persistent_hotspots_top']
            if chosen!='All':p=p[p.borough_clean==chosen]
            p=p[(p.fy2025_tickets>0)&(p.fy2026_tickets>0)].head(25)
            st.dataframe(p,hide_index=True,use_container_width=True)
    st.caption('Street names may represent different directional roadways or intersections. Valid-range precincts are not verified against geographic boundaries. No coordinates are asserted.')

with data_quality:
    st.subheader('Date validity and geographic quality')
    d=scope('date_quality',group=False)
    if not d.empty:
        st.plotly_chart(px.bar(d,x='date_status',y='tickets',color='year_label',barmode='group',
             labels={'date_status':'Date status','tickets':'Tickets'}),use_container_width=True)
        st.dataframe(d.sort_values(['source_fiscal_year','tickets'],ascending=[True,False]),hide_index=True,use_container_width=True)
    g=scope('location_quality',group=False)
    if not g.empty:
        st.plotly_chart(px.bar(g,x='location_quality_status',y='tickets',color='year_label',barmode='group',
             labels={'location_quality_status':'Primary quality status','tickets':'Tickets'}),use_container_width=True)
    st.caption('Location-quality categories are ordered priority flags, not independent, non-overlapping null-check metrics. Some records have multiple issues.')

with methodology:
    st.markdown('''### Interpretation & reproducibility

- The source datasets contain **issued citations**, not the present payment/appeal status and not a measure of actual infraction prevalence.
- FY2025 and FY2026 are fiscal years (July–June). Date exceptions remain in full year totals but are excluded from date-based charts.
- Only codes 7 and 36 are explicitly classified as camera-related. The **Other issuance** group may also contain cameras.
- A hotspot is a frequent *reported street/precinct label*. No precise GIS coordinates are generated or claimed.
- Comparisons of ticket counts do not control for enforcement coverage, traffic volume, vehicle exposure, population or curb-space supply.
- Dashboard CSVs are derived from Gold Parquet aggregates; the dashboard does not load the full ticket dataset.

**Original sources:** [FY2025 NYC Open Data](https://data.cityofnewyork.us/d/m5vz-tzqv) · [FY2026 NYC Open Data](https://data.cityofnewyork.us/d/9mwx-gamw) · [Violation Codes](https://data.cityofnewyork.us/d/ncbg-6agr). 

**Technical reference:** [Apache Spark SQL performance tuning](https://spark.apache.org/docs/latest/sql-performance-tuning.html).
''')
    st.subheader('Download aggregated results')
    tablename=st.selectbox('Gold table',REQUIRED)
    st.download_button('Download selected Gold CSV',data[tablename].to_csv(index=False),file_name=f'{tablename}.csv',mime='text/csv')
