import os
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = 'yuan_kong_zhi_chuang_secret_2026'
    DEBUG = os.getenv('YKZC_DEBUG', '0') == '1'
    HOST = '0.0.0.0'
    PORT = 8787
    HTTP_HOST = '0.0.0.0'
    HTTP_PORT = 5656

    BAIDU_OCR_API_KEY = '5U3ysp72iF62D2xSeb9mPBxy'
    BAIDU_OCR_SECRET_KEY = 'WaMRYVestIqLtwgD6NYGTMHU7B2XKXfM'

    DB_CONFIG = {
        'host': 'localhost',
        'port': 3306,
        'user': 'root',
        'password': '123456',
        'database': 'ykzc_system',
        'charset': 'utf8mb4',
        'autocommit': True,
        'pool_name': 'ykzc_pool',
        'pool_size': 20,
        'pool_reset_session': True,
    }

    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{DB_CONFIG['user']}:{DB_CONFIG['password']}"
        f"@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}"
        f"?charset={DB_CONFIG['charset']}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_size': DB_CONFIG['pool_size'],
        'max_overflow': 10,
        'pool_pre_ping': True,
        'pool_recycle': 1800,
    }
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')