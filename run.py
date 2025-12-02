import time
import json
import threading
from datetime import datetime, timedelta
from configparser import ConfigParser
from flask import Flask
from analyze_logs import parse_log_to_csv
from database_writer import batch_insert_to_db
from cleanup import cleanup_old_data

# 配置文件路径
CONFIG_FILE = "config.ini"

# 最后清理时间
last_cleanup_date = datetime.now().date() - timedelta(days=1)  # 初始化为前一天

lock = threading.Lock()

stop_flag = False


def load_port():
    """加载端口配置"""
    config = ConfigParser()
    config.read(CONFIG_FILE, encoding='utf-8-sig')
    a = config.getint("server", "port")
    return config.getint("server", "port", fallback=18081)


def load_config():
    """加载通用配置"""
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
    cleanup_hour = config.getint("cleanup", "cleanup_hour", fallback=4)  # 默认凌晨4点

    return db_configs, file_mappings, int(interval_time), cleanup_days, cleanup_hour


def log_analyze():
    """解析日志主体逻辑"""
    global last_cleanup_date
    with lock:  # 防止并发运行
        try:
            print(f"{datetime.now()} - 开始日志解析任务")
            db_configs, file_mappings, interval_time, cleanup_days, cleanup_hour = load_config()

            # 遍历所有文件，解析并写入数据库
            for file_alias, file_config in file_mappings.items():
                db_alias = file_config["database"]
                log_file_path = file_config["path"]
                fdl_url = file_config["url"]
                username = file_config.get("username", "1")
                password = file_config.get("password", "1")

                # 解析日志到 CSV
                print(f"{datetime.now()} - 开始解析文件 {file_alias}")
                temp_csv_file = parse_log_to_csv(log_file_path, file_alias, fdl_url, username, password)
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
                last_cleanup_date = now.date()  # 更新清理日期
                print(f"{now} - 数据库清理完成")

        except Exception as e:
            print(f"发生错误: {e}")


def scheduled_task():
    """定时任务线程,循环执行解析日志逻辑"""
    while not stop_flag:
        log_analyze()
        db_configs, _, interval_time, _, _ = load_config()
        print(f"{datetime.now()} - 等待 {interval_time} 分钟后继续......")
        time.sleep(interval_time * 60)


# 启动Flask接口
app = Flask(__name__)


@app.route('/trigger', methods=['GET'])
def trigger():
    """手动触发解析逻辑"""
    print("开始手动触发")
    if lock.locked():
        return app.response_class(
            response=json.dumps({"status": "failed", "message": "逻辑A正在运行，请稍后重试"}, ensure_ascii=False),
            status=409,
            mimetype='application/json'
        )

    threading.Thread(target=log_analyze).start()
    return app.response_class(
        response=json.dumps({"status": "success", "message": "解析逻辑已手动触发"}, ensure_ascii=False),
        status=200,
        mimetype='application/json'
    )


@app.route('/start', methods=['GET'])
def start():
    """启动定时解析"""
    global stop_flag
    if not stop_flag:
        return app.response_class(
            response=json.dumps({"status": "failed", "message": "定时解析已在运行中"}, ensure_ascii=False),
            status=400,
            mimetype='application/json'
        )
    print("启动定时解析")
    stop_flag = False
    threading.Thread(target=scheduled_task, daemon=True).start()
    return app.response_class(
        response=json.dumps({"status": "success", "message": "定时解析启动成功"}, ensure_ascii=False),
        status=200,
        mimetype='application/json'
    )


@app.route('/stop', methods=['GET'])
def stop():
    """停止定时解析"""
    global stop_flag
    if stop_flag:
        return app.response_class(
            response=json.dumps({"status": "failed", "message": "定时解析已停止"}, ensure_ascii=False),
            status=400,
            mimetype='application/json'
        )
    print("关闭定时解析")
    stop_flag = True
    return app.response_class(
        response=json.dumps({"status": "success", "message": "定时解析停止成功"}, ensure_ascii=False),
        status=200,
        mimetype='application/json'
    )


if __name__ == "__main__":
    # 加载端口配置
    port = load_port()

    # 启动定时任务线程
    threading.Thread(target=scheduled_task, daemon=True).start()

    # 启动Flask服务
    app.run(host="0.0.0.0", port=port)
