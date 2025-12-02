import os
import re
import csv
import subprocess
import time
import platform
import requests

# 日志解析正则表达式
step_pattern = re.compile(
    r"\[StepName\] (?P<operator_name>.*?) \| Records (?P<total_records>\d+) rec, (?P<total_bytes>\d+) bytes \| "
    r"Speed (?P<speed>[\d.]+)(?P<unit>[A-Z]+) /s, (?P<speed_rec>[\d.]+) rec/s \| Error (?P<error_records>\d+) rec\| "
    r"WaitTime (?P<wait_time>[\d.]+) s"
)

# 其他路径定义
BASE_DIR = "data"
CSV_DIR = os.path.join(BASE_DIR, "csv")
RECORD_DIR = os.path.join(BASE_DIR, "record")

os.makedirs(CSV_DIR, exist_ok=True)
os.makedirs(RECORD_DIR, exist_ok=True)


# 工具函数
def get_last_line_file(file_alias):
    """获取行号记录文件路径"""
    return os.path.join(RECORD_DIR, f"last_read_line_{file_alias}.txt")


def get_csv_file(file_alias):
    """获取CSV文件路径"""
    return os.path.join(CSV_DIR, f"{file_alias}_parsed.csv")


def read_last_line_number(file_alias):
    """读取上次读取的行号"""
    last_line_file = get_last_line_file(file_alias)
    if os.path.exists(last_line_file):
        with open(last_line_file, "r") as f:
            try:
                return int(f.read().strip())  # 返回记录的行号
            except ValueError:
                print('读取最后一行记录异常，重置为0')
                return 0
    return 0  # 如果文件不存在，返回0


def write_last_line_number(file_alias, line_number):
    """记录当前读取的最后一行行号"""
    last_line_file = get_last_line_file(file_alias)
    with open(last_line_file, "w") as f:
        f.write(str(line_number))


def get_total_line_count(log_file_path):
    """获取文件总行数"""
    if platform.system() != "Windows":  # 在非 Windows 系统上优先尝试 wc -l
        try:
            command = ['wc', '-l', log_file_path]
            result = subprocess.run(command, stdout=subprocess.PIPE, text=True, check=True)
            line_count = result.stdout.split()[0]  # wc 输出的行数在第一部分
            return int(line_count)
        except Exception as e:
            print(f"wc -l 命令失败: {e}")

    # 使用 Python 遍历统计行数
    try:
        start = time.time()
        with open(log_file_path, "r", encoding="utf-8") as file:
            for line_count, _ in enumerate(file, start=1):
                pass
        print(f"Python 行数统计耗时: {time.time() - start:.2f}秒")
        return line_count
    except Exception as e:
        print(f"读取文件失败: {e}")
        return -1


def extract_relevant_lines_with_stream(log_file_path, start_line, end_line="$"):
    """使用 sed 和 awk 命令提取日志块"""
    command = (
        f"sed -n '{start_line},{end_line}p' {log_file_path} | "
        "awk '/TotalWrite/ { print prevLine; print; prevLine = \"\"; next; } "
        r"/\[StepName]/ { print; } "
        r"{ prevLine = $0; }'"
    )
    print(f"执行命令: {command}")
    process = subprocess.Popen(command, shell=True, stdout=subprocess.PIPE, text=True)
    return process.stdout  # 返回流式输出


def convert_speed_to_kbps(speed, unit):
    """将速度单位统一转换为 KB/s"""
    speed = float(speed)
    unit = unit.upper()
    if unit == "B":
        return speed / 1024
    if unit == "KB":
        return speed
    elif unit == "MB":
        return speed * 1024
    elif unit == "GB":
        return speed * 1024 ** 2
    elif unit == "TB":
        return speed * 1024 ** 3
    else:
        raise ValueError(f"未知单位：{unit}")


def get_jar_time(fdl_url, username, password):
    login_url = fdl_url + "/login"
    info_url = fdl_url + "/v10/register/info"

    try:
        # 登录获取 token
        login_payload = {
            "username": username,
            "password": password
        }
        login_response = requests.post(login_url, json=login_payload)
        if login_response.status_code != 200:
            return None

        login_data = login_response.json()
        token = login_data.get("data").get("accessToken")
        if not token:
            return None

        # 使用 token 获取注册信息
        headers = {
            "Authorization": f"Bearer {token}"
        }
        info_response = requests.get(info_url, headers=headers)
        if info_response.status_code != 200:
            return None

        info_data = info_response.json()

        # Step 3: 解析 jarTime
        target_key = "DP-Activator_Module_Name"
        id_info_list = info_data.get("data", {}).get("idInfoList", [])
        if not id_info_list:
            return None

        version_info = id_info_list[0].get("ob", {}).get("versionInfo", [])
        target_jar_time = next(
            (item["jarTime"] for item in version_info if item.get("nameLocaleKey") == target_key),
            None
        )

        return target_jar_time

    except requests.RequestException:
        return None


def parse_log_to_csv(log_file_path, file_alias, fdl_url, username, password):
    """解析日志并存储到CSV文件中"""
    last_line_number = read_last_line_number(file_alias)
    total_lines = get_total_line_count(log_file_path)

    if total_lines == -1:
        print(f"无法获取文件总行数，跳过解析")
        return None

    # 如果文件被重置（总行数小于记录的行号），从头开始读取
    if total_lines < last_line_number:
        last_line_number = 0

    # 获取当前jar包版本
    jar_time = get_jar_time(fdl_url, username, password)

    temp_csv_file = get_csv_file(file_alias)
    with open(temp_csv_file, "w", newline="", encoding="utf-8") as csv_file:
        csv_writer = csv.writer(csv_file)
        csv_writer.writerow([
            "environment_name", "record_time", "work_name", "job_name", "operator_name", "thread_id", "job_id",
            "total_records", "total_bytes", "speed_kb", "speed_rec", "error_records", "wait_time", "jar_time"
        ])
        stream = extract_relevant_lines_with_stream(log_file_path, last_line_number + 1, total_lines)
        process_relevant_lines(stream, csv_writer, file_alias, jar_time)

    # 更新最后读取的行号
    write_last_line_number(file_alias, total_lines)
    return temp_csv_file


def process_relevant_lines(stream, csv_writer, file_alias, jar_time):
    """流式处理日志内容"""
    buffer = []
    total_processed = 0  # 统计写入csv的行数
    for line in stream:
        line = line.strip()
        if re.match(r"^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}", line):  # 匹配新的时间戳块
            if buffer:
                total_processed += process_log_block(buffer, csv_writer, file_alias, jar_time)
                buffer = []
        buffer.append(line)
    if buffer:
        total_processed += process_log_block(buffer, csv_writer, file_alias, jar_time)

    print(f"输出到csv的日志行数: {total_processed}")
    return total_processed


def process_log_block(log_block, csv_writer, file_alias, jar_time):
    """处理日志块并将解析结果写入 CSV"""
    block_str = "\n".join(log_block)

    # 检查是否有以 [StepName] 开头的行
    if not any(line.lstrip().startswith("[StepName]") for line in log_block):
        return 0 # 无效块，直接跳过

    # 提取公共信息
    match = re.search(
        r"(?P<record_time>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}) calculate-job-executor-(?P<thread_id>\d+)-job\[(?P<job_id>\d+)\]-workName\[(?P<work_name>.*?)\]-jobName\[(?P<job_name>.*?)\].*?\n",
        block_str
    )
    if not match:
        return 0

    record_time = match.group("record_time")
    work_name = match.group("work_name")
    job_name = match.group("job_name")
    job_id = match.group("job_id")
    thread_id = match.group("thread_id")

    success_count = 0  # 统计成功写入行数

    # 提取 Step 信息
    for step_match in step_pattern.finditer(block_str):
        speed_kb = convert_speed_to_kbps(step_match.group("speed"), step_match.group("unit"))
        csv_writer.writerow([
            file_alias,
            record_time,
            work_name,
            job_name,
            step_match.group("operator_name"),
            thread_id,
            job_id,
            int(step_match.group("total_records")),
            int(step_match.group("total_bytes")),
            speed_kb,
            float(step_match.group("speed_rec")),
            int(step_match.group("error_records")),
            float(step_match.group("wait_time")),
            jar_time
        ])

        success_count += 1

    return success_count
