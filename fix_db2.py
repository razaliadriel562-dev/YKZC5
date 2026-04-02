from app import app, db
import pymysql

conn = pymysql.connect(
    host='localhost',
    port=3306,
    user='root',
    password='123456',
    database='ykzc_system'
)
cursor = conn.cursor()

try:
    cursor.execute("ALTER TABLE material ADD COLUMN image_url VARCHAR(300) NULL")
    print('image_url 字段添加成功')
except:
    print('image_url 字段已存在')

conn.commit()
conn.close()
print('完成！')
