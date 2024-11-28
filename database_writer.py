import mysql.connector
import csv


def batch_insert_to_db(db_config, table_name, csv_file):
    """批量插入CSV数据到数据库"""
    conn = mysql.connector.connect(**db_config)
    cursor = conn.cursor()

    with open(csv_file, 'r', encoding='utf-8') as file:
        csv_reader = csv.reader(file)
        next(csv_reader)  # 跳过标题行

        batch = []
        for row in csv_reader:
            batch.append(row)

            # 每1024条数据插入一次
            if len(batch) == 1024:
                try:
                    insert_batch(cursor, table_name, batch)
                    conn.commit()
                    batch = []
                except mysql.connector.Error as e:
                    handle_insert_error(e, cursor, conn, table_name, batch)

        # 插入剩余数据
        if batch:
            try:
                insert_batch(cursor, table_name, batch)
                conn.commit()
            except mysql.connector.Error as e:
                handle_insert_error(e, cursor, conn, table_name, batch)

    cursor.close()
    conn.close()


def insert_batch(cursor, table_name, batch):
    """插入一批数据"""
    insert_query = f"""
    INSERT INTO {table_name} (
        record_time, work_name, job_name, operator_name, thread_id, job_id,
        total_records, total_bytes, speed_mb, speed_rec, error_records, wait_time
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    cursor.executemany(insert_query, batch)


def handle_insert_error(error, cursor, conn, table_name, batch):
    """处理插入错误"""
    print(f"批量插入失败，错误: {error}")
    conn.rollback()

    # 降级为单条插入
    for row in batch:
        try:
            insert_batch(cursor, table_name, [row])
            conn.commit()
        except mysql.connector.errors.IntegrityError:
            # 忽略主键冲突错误
            print(f"数据重复，忽略: {row}")
        except mysql.connector.Error as e:
            print(f"单条插入失败，错误: {e}, 数据: {row}")
