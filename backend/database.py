from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, DateTime, UniqueConstraint
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import datetime
from config import DATABASE_URL

engine = create_engine(
    DATABASE_URL, 
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class GeocodingCache(Base):
    __tablename__ = "geocoding_cache"
    
    id = Column(Integer, primary_key=True, index=True)
    address = Column(String, index=True)
    pin_code = Column(String, index=True)
    latitude = Column(Float)
    longitude = Column(Float)
    is_bengaluru = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    __table_args__ = (UniqueConstraint('address', 'pin_code', name='_address_pincode_uc'),)

class ErrorLog(Base):
    __tablename__ = "error_log"
    
    id = Column(Integer, primary_key=True, index=True)
    address = Column(String)
    pin_code = Column(String)
    error_reason = Column(String)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)

def init_db():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
