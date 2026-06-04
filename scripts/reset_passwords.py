import hashlib
import os
import sys
from pathlib import Path

# 添加项目路径到Python路径
BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.append(str(BASE_DIR))

from sqlalchemy import create_engine, update
from sqlalchemy.orm import sessionmaker

# 数据库连接
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://agent:agent123@localhost:5433/customer_service",
)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def hash_password(password: str) -> str:
    """SHA256密码哈希"""
    return hashlib.sha256(password.encode()).hexdigest()


def reset_all_passwords(new_password: str = "123456"):
    """将所有用户密码重置为指定密码"""
    db = SessionLocal()
    try:
        # 计算新密码的哈希值
        new_password_hash = hash_password(new_password)
        print(f"新密码 '{new_password}' 的哈希值: {new_password_hash}")
        
        # 更新所有用户的密码
        from app.db.models import Customer
        
        stmt = update(Customer).values(password_hash=new_password_hash)
        result = db.execute(stmt)
        db.commit()
        
        print(f"成功更新了 {result.rowcount} 个用户的密码")
        
    except Exception as e:
        db.rollback()
        print(f"更新失败: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    reset_all_passwords()
