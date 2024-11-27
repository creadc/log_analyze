import os
import re
import csv

# 日志解析正则表达式
log_pattern = re.compile(
    r"(?P<record_time>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}) .*?workName\[(?P<work_name>.*?)\]-jobName\[(?P<job_name>.*?)\].*?"
    r"\[StepName\] (?P<operator_name>.*?) \| Records (?P<total_records>\d+) rec, (?P<total_bytes>\d+) bytes \| Speed (?P<speed_mb>[\d.]+)MB /s, (?P<speed_rec>[\d.]+) rec/s \| Error (?P<error_records>\d+) rec\| WaitTime (?P<wait_time>[\d.]+) s"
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


def parse_log_to_csv(log_file_path, file_alias):
    """解析日志并存储到CSV文件中"""
    last_line_number = read_last_line_number(file_alias)
    temp_csv_file = get_csv_file(file_alias)

    with open(log_file_path, 'r', encoding='utf-8') as file, open(temp_csv_file, 'w', newline='', encoding='utf-8') as csv_file:
        lines = file.readlines()
        current_last_line_number = len(lines) - 1  # 当前日志文件的最后一行行号

        # 判断文件是否被清空或重置
        if current_last_line_number < last_line_number:
            # 文件被清空或重置，从头开始读取
            lines_to_parse = lines
            last_line_number = -1
        else:
            # 增量读取新增的部分
            lines_to_parse = lines[last_line_number + 1 :]

        csv_writer = csv.writer(csv_file)
        csv_writer.writerow([
            "record_time", "work_name", "job_name", "operator_name",
            "total_records", "total_bytes", "speed_mb", "speed_rec",
            "error_records", "wait_time"
        ])

        for idx, line in enumerate(lines_to_parse, start=last_line_number + 1):
            match = log_pattern.search(line)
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

        write_last_line_number(file_alias, current_last_line_number)

    return temp_csv_file
