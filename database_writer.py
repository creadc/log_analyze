from datetime import datetime

import mysql.connector
import csv

CREATE_TABLE_SQL = """
CREATE TABLE `{table_name}` (
    `environment_name` varchar(255) NOT NULL,
    `record_time` datetime NOT NULL,
    `work_name` varchar(255) NOT NULL,
    `job_name` varchar(255) NOT NULL,
    `operator_name` varchar(255) NOT NULL,
    `thread_id` int(11) NOT NULL,
    `job_id` int(11) NOT NULL,
    `total_records` bigint(20) DEFAULT NULL,
    `total_bytes` bigint(20) DEFAULT NULL,
    `speed_kb` float DEFAULT NULL,
    `speed_rec` int(11) DEFAULT NULL,
    `error_records` bigint(20) DEFAULT NULL,
    `wait_time` float DEFAULT NULL,
    `jar_time` varchar(255) DEFAULT NULL,
    `insert_time` datetime  DEFAULT NULL,
    PRIMARY KEY (`environment_name`, `record_time`,`work_name`,`job_name`,`operator_name`)
)
"""


def batch_insert_to_db(db_config, csv_file):
    """批量插入CSV数据到数据库"""
    table_name = db_config.get("table")
    if not table_name:
        print("配置中未找到表名，跳过入库操作")
        return

    conn = mysql.connector.connect(**{k: db_config[k] for k in ("host", "port", "user", "password", "database")})
    cursor = conn.cursor()

    # 检查表是否存在，不存在则创建
    ensure_table_exists(cursor, table_name)

    total_inserted = 0  # 总插入成功的行数
    with open(csv_file, 'r', encoding='utf-8') as file:
        csv_reader = csv.reader(file)
        next(csv_reader)  # 跳过标题行

        batch = []
        for row in csv_reader:
            # 新增一列插入时间
            insert_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            row.append(insert_time)

            batch.append(row)

            # 每1024条数据插入一次
            if len(batch) == 1024:
                total_inserted += process_batch(cursor, conn, table_name, batch)
                batch = []

        # 插入剩余数据
        if batch:
            total_inserted += process_batch(cursor, conn, table_name, batch)

    cursor.close()
    conn.close()
    print(f"成功入库的行数: {total_inserted}")


def ensure_table_exists(cursor, table_name):
    """确保表存在，不存在则创建"""
    try:
        # 检查表是否存在
        cursor.execute(f"SHOW TABLES LIKE '{table_name}'")
        result = cursor.fetchone()
        if result is None:
            # 如果表不存在，则创建
            create_table_query = CREATE_TABLE_SQL.format(table_name=table_name)
            cursor.execute(create_table_query)
            print(f"表 {table_name} 不存在，已创建")
    except mysql.connector.Error as e:
        print(f"检查或创建表失败: {e}")
        raise


def process_batch(cursor, conn, table_name, batch):
    """处理一批数据，包括错误处理"""
    inserted_count = 0
    try:
        insert_batch(cursor, table_name, batch)
        conn.commit()
        inserted_count += len(batch)
    except mysql.connector.Error as e:
        print(f"批量插入失败，错误: {e}")
        conn.rollback()
        # 降级为单条插入
        for row in batch:
            try:
                insert_batch(cursor, table_name, [row])
                conn.commit()
                inserted_count += 1
            except mysql.connector.errors.IntegrityError:
                print(f"数据重复，忽略: {row}")
            except mysql.connector.Error as e:
                print(f"单条插入失败，错误: {e}, 数据: {row}")
    return inserted_count


def insert_batch(cursor, table_name, batch):
    """插入一批数据"""
    insert_query = f"""
    INSERT INTO {table_name} (
        environment_name, record_time, work_name, job_name, operator_name, thread_id, job_id,
        total_records, total_bytes, speed_kb, speed_rec, error_records, wait_time, jar_time, insert_time
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    cursor.executemany(insert_query, batch)
