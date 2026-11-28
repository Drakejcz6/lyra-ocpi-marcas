import os

import pyodbc
from dotenv import load_dotenv

load_dotenv()  # si existe .env lo carga, si no, ignora


def connect_to_sql_server():
    """
    Conexión a SQL Server con Windows Authentication.
    :return: connection object o None si hay error.
    """
    server = os.getenv("SQL_SERVER")
    database = os.getenv("SQL_DATABASE")
    port = os.getenv("SQL_PORT", "1433")

    connection_string = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={server},{port};"
        f"DATABASE={database};"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes"
    )

    try:
        conn = pyodbc.connect(connection_string)
        print("Conexión a SQL Server establecida.")
        return conn
    except pyodbc.Error as e:
        print(f"Error al conectar a la base de datos: {e}")
        return None


def close_connection(conn):
    """Cierra la conexión."""
    if conn:
        conn.close()
        print("Conexión cerrada.")
