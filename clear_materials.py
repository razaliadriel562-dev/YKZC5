import pymysql

conn = pymysql.connect(
    host='localhost',
    port=3306,
    user='root',
    password='123456',
    database='ykzc_system'
)
cursor = conn.cursor()

cursor.execute("DELETE FROM inventory_log")
print(f'已清空 {cursor.rowcount} 条领用记录')

cursor.execute("DELETE FROM material")
print(f'已清空 {cursor.rowcount} 条物料记录')

conn.commit()
conn.close()
print('物料资料清除完成！')
