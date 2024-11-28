import os
import re
import csv
import subprocess
import time

# 日志解析正则表达式（完整匹配整个块）
log_pattern = re.compile(
    r"(?P<record_time>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}) .*?workName\[(?P<work_name>.*?)\]-jobName\[(?P<job_name>.*?)\].*?"
    r"\[StepName\] (?P<operator_name>.*?) \| Records (?P<total_records>\d+) rec, (?P<total_bytes>\d+) bytes \| "
    r"Speed (?P<speed_mb>[\d.]+)MB /s, (?P<speed_rec>[\d.]+) rec/s \| Error (?P<error_records>\d+) rec\| WaitTime (?P<wait_time>[\d.]+) s",
    re.DOTALL  # 允许正则跨行匹配
)

BASE_DIR = "data"
CSV_DIR = os.path.join(BASE_DIR, "csv")
RECORD_DIR = os.path.join(BASE_DIR, "record")

os.makedirs(CSV_DIR, exist_ok=True)
os.makedirs(RECORD_DIR, exist_ok=True)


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
                return -1  # 如果文件内容无效，返回-1
    return -1  # 如果文件不存在，返回-1


def write_last_line_number(file_alias, line_number):
    """记录当前读取的最后一行行号"""
    last_line_file = get_last_line_file(file_alias)
    with open(last_line_file, "w") as f:
        f.write(str(line_number))


def get_total_line_count(log_file_path):
    """获取文件总行数"""
    try:
        # start = time.time()
        with open(log_file_path, "r", encoding="utf-8") as file:
            # 遍历文件每一行，使用 enumerate 快速统计行数
            for line_count, _ in enumerate(file, start=1):
                pass
        # print(time.time() - start)
        return line_count
    except Exception as e:
        print(f"获取文件总行数失败: {e}")
        return -1


def parse_log_to_csv(log_file_path, file_alias):
    """解析日志并存储到CSV文件中"""
    last_line_number = read_last_line_number(file_alias)
    total_lines = get_total_line_count(log_file_path)

    if total_lines == -1:
        print("无法获取文件总行数，跳过解析")
        return None

    # 如果文件被重置（总行数小于记录的行号），从头开始读取
    if total_lines < last_line_number:
        last_line_number = -1

    temp_csv_file = get_csv_file(file_alias)

    with open(log_file_path, "r", encoding="utf-8") as file, open(temp_csv_file, "w", newline="",
                                                                  encoding="utf-8") as csv_file:
        csv_writer = csv.writer(csv_file)
        csv_writer.writerow([
            "record_time", "work_name", "job_name", "operator_name",
            "total_records", "total_bytes", "speed_mb", "speed_rec",
            "error_records", "wait_time"
        ])

        # 跳过已处理的行
        for _ in range(last_line_number + 1):
            file.readline()

        buffer = []  # 用于存储分块的日志内容
        current_line_number = last_line_number

        for line in file:
            current_line_number += 1
            if line.strip() == "":  # 空行是块的分隔符
                if buffer:  # 如果 buffer 非空，处理该块
                    process_log_block(buffer, csv_writer)
                    buffer = []  # 清空缓冲区
            else:
                buffer.append(line.strip())  # 去掉行首尾的多余空格

            # 如果读取到终止行号，停止读取
            if current_line_number >= total_lines:
                break

        # 处理最后一块
        if buffer:
            process_log_block(buffer, csv_writer)

    # 更新最后读取的行号
    write_last_line_number(file_alias, current_line_number)
    return temp_csv_file


def process_log_block(log_block, csv_writer):
    """处理日志块并将解析结果写入 CSV"""
    log_data = "".join(log_block).strip()  # 将块拼接成完整字符串并去掉多余空格和换行

    # 调试输出拼接后的日志块
    # print(f"Processing log block:\n{log_data}\n{'-'*40}")

    # 使用完整正则表达式匹配日志块
    match = log_pattern.search(log_data)
    if match:
        csv_writer.writerow([
            match.group('record_time'),
            match.group('work_name'),
            match.group('job_name'),
            match.group('operator_name'),
            int(match.group('total_records')),
            int(match.group('total_bytes')),
            float(match.group('speed_mb')),
            float(match.group('speed_rec')),
            int(match.group('error_records')),
            float(match.group('wait_time'))
        ])
    else:
        print(f"No match found for block:\n{log_data}\n{'-'*40}")