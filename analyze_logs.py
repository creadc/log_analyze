import os
import platform
import re
import csv
import subprocess
import time

# 日志解析正则表达式
log_pattern = re.compile(
    r"(?P<record_time>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}) calculate-job-executor-(?P<thread_id>\d+)-job\[(?P<job_id>\d+)\]-workName\[(?P<work_name>.*?)\]-jobName\[(?P<job_name>.*?)\].*?\n"
    r"TotalWrite .*?\n"
    r"\[StepName\] (?P<source_operator>.*?) \| Records (?P<source_records>\d+) rec, (?P<source_bytes>\d+) bytes \| Speed (?P<source_speed>[\d.]+)(?P<source_unit>[A-Z]+) /s, (?P<source_rec_speed>[\d.]+) rec/s \| Error (?P<source_errors>\d+) rec\| WaitTime (?P<source_wait>[\d.]+) s\n"
    r"\[StepName\] (?P<target_operator>.*?) \| Records (?P<target_records>\d+) rec, (?P<target_bytes>\d+) bytes \| Speed (?P<target_speed>[\d.]+)(?P<target_unit>[A-Z]+) /s, (?P<target_rec_speed>[\d.]+) rec/s \| Error (?P<target_errors>\d+) rec\| WaitTime (?P<target_wait>[\d.]+) s",
    re.MULTILINE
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


def convert_speed_to_kbps(speed, unit):
    """
    将速度单位统一转换为 KB/s
    :param speed: 原始速度值（浮点数或字符串形式）
    :param unit: 原始速度单位（字符串，如 KB、MB、GB、TB）
    :return: 转换为 KB/s 的浮点值
    """
    speed = float(speed)  # 确保为浮点类型
    unit = unit.strip().upper()  # 去掉可能的空格并转换为大写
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
            "record_time", "work_name", "job_name", "operator_name", "thread_id", "job_id",
            "total_records", "total_bytes", "speed_kb", "speed_rec", "error_records", "wait_time"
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
    log_data = "\n".join(log_block).strip()  # 拼接块为完整的字符串

    # 匹配所有满足条件的日志段
    matches = log_pattern.finditer(log_data)

    for match in matches:
        # 提取并转换速度单位
        source_speed = convert_speed_to_kbps(match.group('source_speed'), match.group('source_unit'))
        target_speed = convert_speed_to_kbps(match.group('target_speed'), match.group('target_unit'))

        # 第一行数据：数据来源
        csv_writer.writerow([
            match.group('record_time'),
            match.group('work_name'),
            match.group('job_name'),
            match.group('source_operator'),
            match.group('thread_id'),
            match.group('job_id'),
            int(match.group('source_records')),
            int(match.group('source_bytes')),
            source_speed,
            float(match.group('source_rec_speed')),
            int(match.group('source_errors')),
            float(match.group('source_wait'))
        ])
        # 第二行数据：数据去向
        csv_writer.writerow([
            match.group('record_time'),
            match.group('work_name'),
            match.group('job_name'),
            match.group('target_operator'),
            match.group('thread_id'),
            match.group('job_id'),
            int(match.group('target_records')),
            int(match.group('target_bytes')),
            target_speed,
            float(match.group('target_rec_speed')),
            int(match.group('target_errors')),
            float(match.group('target_wait'))
        ])
