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
    cursor.execute("ALTER TABLE meeting_record ADD COLUMN start_date DATE NULL")
    print('start_date 字段添加成功')
except:
    print('start_date 字段已存在或添加失败')

try:
    cursor.execute("ALTER TABLE meeting_record ADD COLUMN end_date DATE NULL")
    print('end_date 字段添加成功')
except:
    print('end_date 字段已存在或添加失败')

conn.commit()
conn.close()
print('完成！')
