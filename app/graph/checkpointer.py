import os

from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
import atexit

load_dotenv()


def create_checkpointer():
    url = os.getenv("DATABASE_URL")
    if not url:
        print("DATABASE_URL not set: paused runs are kept in memory only")
        return InMemorySaver()

    pool = ConnectionPool(
        url,
        kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0},
    )
    atexit.register(pool.close)
    saver = PostgresSaver(pool)
    saver.setup()  # creates the tables the first time
    return saver