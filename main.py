import datetime
import os
import shutil
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

# Колонки: пользователь (с широким полем, чтобы имя не обрезалось), PID, PID родителя, %CPU, %MEM, команда
PS_COMMAND = ["ps", "-eo", "user:32,pid,ppid,pcpu,pmem,args"]


@dataclass
class Process:
    user: str
    pid: int
    cpu: float
    mem: float
    command: str


def get_ps_output():
    """Запускает ps и возвращает его вывод текстом."""
    if shutil.which("ps") is None:
        raise RuntimeError(
            "Команда ps не найдена. Скрипт работает только в Linux "
            "(в Windows запусти его в WSL, Docker или виртуальной машине)."
        )
    try:
        result = subprocess.run(
            PS_COMMAND,
            capture_output=True,
            text=True,
            check=True,
            env={**os.environ, "LC_ALL": "C"},  # чтобы дробные числа были с точкой, а не с запятой
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError(f"ps завершился с ошибкой: {error.stderr.strip()}") from error
    return result.stdout


def parse_processes(ps_output, exclude_ppid=None):
    """Превращает вывод ps в список процессов.

    Процессы, у которых родитель exclude_ppid, пропускаются: так мы не считаем сам запущенный ps.
    """
    processes = []
    for line in ps_output.splitlines()[1:]:  # первая строка это заголовок
        fields = line.split(None, 5)
        if len(fields) < 5:
            continue
        user, pid, ppid, cpu, mem = fields[:5]
        if exclude_ppid is not None and int(ppid) == exclude_ppid:
            continue
        # Команда может быть пустой или с пробелами: берём только путь к программе
        command = fields[5].split()[0] if len(fields) == 6 and fields[5].strip() else "?"
        processes.append(Process(user, int(pid), float(cpu), float(mem), command))

    if not processes:
        raise RuntimeError("ps вернул пустой список процессов")
    return processes


def find_heaviest(processes, field):
    """Процесс с наибольшим значением поля (cpu или mem). None, если у всех ноль."""
    top = max(processes, key=lambda process: getattr(process, field))
    return top if getattr(top, field) > 0 else None


def describe(process, field):
    if process is None:
        return "нет (все процессы на 0.0%)"
    return f"{process.command} (PID {process.pid}, {getattr(process, field)}%)"


def build_report(processes):
    """Собирает отчёт: возвращает список строк."""
    processes_by_user = Counter(process.user for process in processes)
    total_cpu = round(sum(process.cpu for process in processes), 1)
    total_mem = round(sum(process.mem for process in processes), 1)

    lines = [
        "Отчёт о состоянии системы:",
        f"Пользователи системы: {', '.join(processes_by_user)}",
        f"Процессов запущено: {len(processes)}",
        "Пользовательских процессов:",
    ]
    lines += [f"{user}: {count}" for user, count in processes_by_user.items()]
    lines += [
        f"Всего памяти используется: {total_mem}%",
        f"Всего CPU используется: {total_cpu}% (сумма %CPU из ps, среднее за время жизни процессов)",
        f"Больше всего памяти использует: {describe(find_heaviest(processes, 'mem'), 'mem')}",
        f"Больше всего CPU использует: {describe(find_heaviest(processes, 'cpu'), 'cpu')}",
    ]
    return lines


def report_filename(moment):
    """Имя файла отчёта. Без двоеточия: оно недопустимо в именах файлов Windows."""
    return moment.strftime("%d-%m-%Y-%H-%M") + "-scan.txt"


def save_report(lines, path):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    try:
        processes = parse_processes(get_ps_output(), exclude_ppid=os.getpid())
    except RuntimeError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1

    lines = build_report(processes)
    print("\n".join(lines))
    save_report(lines, Path(report_filename(datetime.datetime.now())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
