import socket


def check_db_reachable(host: str, port: int, timeout: float = 3.0) -> str | None:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return None
    except socket.timeout:
        return f"Таймаут {timeout}s при подключении к {host}:{port}"
    except ConnectionRefusedError:
        return f"Порт {host}:{port} отклоняет подключения (PostgreSQL не запущен?)"
    except OSError as e:
        return f"Сетевая ошибка при подключении к {host}:{port}: {e}"