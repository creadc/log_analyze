import time
import json
from datetime import datetime, timedelta
from configparser import ConfigParser
from analyze_logs import parse_log_to_csv
from database_writer import batch_insert_to_db
from cleanup import cleanup_old_data

# 配置文件路径
CONFIG_FILE = "config.ini"


def load_config():
    """加载配置文件"""
    config = ConfigParser()
    config.read(CONFIG_FILE, encoding='utf-8-sig')

    # 数据库配置
    db_configs = {
        alias: json.loads(config.get("databases", alias))
        for alias in config.options("databases")
    }

    # 要解析的文件
    file_mappings = {
        alias: json.loads(config.get("files", alias))
        for alias in config.options("files")
    }

    # 间隔时长
    interval_time = config.get("other", "interval_time", fallback=600)

    # 清理配置
    cleanup_days = config.getint("cleanup", "cleanup_days", fallback=7)
    cleanup_hour = config.get("cleanup", "cleanup_hour", fallback="04:00")

    return db_configs, file_mappings, interval_time, cleanup_days, cleanup_hour


def main():
    """主函数"""
    # 初始化 last_cleanup_date 为前一天
    last_cleanup_date = datetime.now().date() - timedelta(days=1)

    while True:
        try:
            print(f"{datetime.now()} - 开始日志解析任务")
            db_configs, file_mappings, interval_time, cleanup_days, cleanup_hour = load_config()
            for file_alias, file_config in file_mappings.items():
                db_alias = file_config["database"]
                log_file_path = file_config["path"]
                fdl_url = file_config["url"]

                # 解析日志到 CSV
                print(f"{datetime.now()} - 开始解析文件 {file_alias}")
                temp_csv_file = parse_log_to_csv(log_file_path, file_alias, fdl_url)
                print(f"{datetime.now()} - 文件 {file_alias} 解析完成，生成 CSV: {temp_csv_file}")

                if temp_csv_file is not None:
                    # 写入数据库
                    print(f"{datetime.now()} - 开始将文件 {file_alias} 数据写入数据库 {db_alias}")
                    batch_insert_to_db(db_configs[db_alias], temp_csv_file)
                    print(f"{datetime.now()} - 文件 {file_alias} 数据写入数据库 {db_alias} 完成")

            # 检查是否到清理时间
            now = datetime.now()
            if last_cleanup_date is None or (now.hour == cleanup_hour and now.date() != last_cleanup_date):
                print(f"{now} - 开始清理数据库数据")
                cleanup_old_data(db_configs, file_mappings, cleanup_days)
                last_cleanup_date = now.date()  # 记录本次清理日期
                print(f"{now} - 数据库清理完成")

            print(f"{datetime.now()} - 等待 {interval_time} 分钟后继续......")
        except Exception as e:
            print(f"发生错误: {e}")
        time.sleep(int(interval_time)*60)


if __name__ == "__main__":
    main()
