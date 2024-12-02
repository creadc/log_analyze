from datetime import datetime, timedelta
import mysql.connector


def cleanup_old_data(db_configs, file_mappings, cleanup_days):
    """清理过期数据,只清理 file_mappings 引用的数据库"""
    # 提取 file_mappings 中用到的数据库别名
    used_databases = {file_config["database"] for file_config in file_mappings.values()}

    for db_alias in used_databases:
        db_config = db_configs.get(db_alias)
        if not db_config:
            print(f"{datetime.now()} - 配置中未找到数据库 {db_alias}，跳过清理")
            continue

        table_name = db_config.get("table")
        if not table_name:
            print(f"{datetime.now()} - 数据库 {db_alias} 未配置表，跳过清理")
            continue

        try:
            # 连接数据库并执行清理操作
            conn = mysql.connector.connect(
                **{k: db_config[k] for k in ("host", "port", "user", "password", "database")})
            cursor = conn.cursor()
            cleanup_date = datetime.now() - timedelta(days=cleanup_days)

            delete_query = f"DELETE FROM {table_name} WHERE record_time < %s"
            cursor.execute(delete_query, (cleanup_date,))
            conn.commit()
            print(f"{datetime.now()} - 清理数据库 {db_alias} 表 {table_name} 数据，早于 {cleanup_date} 的记录已删除")

            cursor.close()
            conn.close()
        except Exception as e:
            print(f"清理数据库 {db_alias} 失败: {e}")