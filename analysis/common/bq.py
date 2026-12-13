"""BigQuery connection helper.

The first run opens a Google sign-in page in the browser. After approval the
credentials are cached on this computer (outside the project folder), so later
runs connect without asking again.
"""
import pydata_google_auth
from google.cloud import bigquery

PROJECT_ID = "keila-portfolio"
SCOPES = ["https://www.googleapis.com/auth/bigquery"]


def get_client() -> bigquery.Client:
    credentials = pydata_google_auth.get_user_credentials(SCOPES, use_local_webserver=True)
    return bigquery.Client(project=PROJECT_ID, credentials=credentials)


def query_df(sql: str):
    """Run a query and return the result as a pandas DataFrame."""
    return get_client().query(sql).to_dataframe()


if __name__ == "__main__":
    df = query_df("""
        SELECT COUNT(*) AS sessions, SUM(totals.transactions) AS purchases
        FROM `bigquery-public-data.google_analytics_sample.ga_sessions_*`
    """)
    print(df)
