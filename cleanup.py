from datetime import datetime, timedelta
import mysql.connector


def cleanup_old_data(db_configs, cleanup_days):
    """清理过期数据"""
    for db_alias, db_config in db_configs.items():
        try:
            conn = mysql.connector.connect(**db_config)
            cursor = conn.cursor()

            cleanup_date = datetime.now() - timedelta(days=cleanup_days)
            delete_query = "DELETE FROM log_data WHERE record_time < %s"
            cursor.execute(delete_query, (cleanup_date,))
            conn.commit()

            print(f"{datetime.now()} - 清理数据库 {db_alias} 数据，早于 {cleanup_date} 的记录已删除")
            cursor.close()
            conn.close()
        except Exception as e:
            print(f"清理数据库 {db_alias} 失败: {e}")
