from datetime import datetime, date
from fastapi import FastAPI, Depends, HTTPException, status, Query
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship

SQLALCHEMY_DATABASE_URL = "sqlite:///./sirius_arenda.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class RoomModel(Base):
    __tablename__ = "rooms"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    capacity = Column(Integer, nullable=False)
    equipment = Column(String, default="")
    bookings = relationship("BookingModel", back_populates="room", cascade="all, delete-orphan")


class BookingModel(Base):
    __tablename__ = "bookings"
    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), nullable=False)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    user_name = Column(String, nullable=False)
    status = Column(String, default="активно")
    room = relationship("RoomModel", back_populates="bookings")


Base.metadata.create_all(bind=engine)


class RoomCreate(BaseModel):
    name: str
    capacity: int
    equipment: str | None = ""


class RoomResponse(BaseModel):
    id: int
    name: str
    capacity: int
    equipment: str

    class Config: from_attributes = True


class BookingCreate(BaseModel):
    room_id: int
    start_time: datetime
    end_time: datetime
    user_name: str


class BookingResponse(BaseModel):
    id: int
    room_id: int
    start_time: datetime
    end_time: datetime
    user_name: str
    status: str

    class Config: from_attributes = True

app = FastAPI(title="«Сириус.Аренда» — REST API")

@app.post("/rooms", response_model=RoomResponse, status_code=status.HTTP_201_CREATED)
def create_room(room_data: RoomCreate, db: Session = Depends(get_db)):
    if room_data.capacity <= 0:
        raise HTTPException(status_code=400, detail="Вместимость должна быть больше 0")
    db_room = RoomModel(name=room_data.name, capacity=room_data.capacity, equipment=room_data.equipment)
    db.add(db_room)
    db.commit()
    db.refresh(db_room)
    return db_room


@app.get("/rooms", response_model=list[RoomResponse])
def get_rooms(db: Session = Depends(get_db)):
    return db.query(RoomModel).all()


@app.get("/rooms/{id}", response_model=RoomResponse)
def get_room(id: int, db: Session = Depends(get_db)):
    room = db.query(RoomModel).filter(RoomModel.id == id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Пространство не найдено")
    return room


@app.put("/rooms/{id}", response_model=RoomResponse)
def update_room(id: int, room_data: RoomCreate, db: Session = Depends(get_db)):
    room = db.query(RoomModel).filter(RoomModel.id == id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Пространство не найдено")
    if room_data.capacity <= 0:
        raise HTTPException(status_code=400, detail="Вместимость должна быть больше 0")
    room.name = room_data.name
    room.capacity = room_data.capacity
    room.equipment = room_data.equipment
    db.commit()
    db.refresh(room)
    return room


@app.delete("/rooms/{id}", status_code=status.HTTP_200_OK)
def delete_room(id: int, db: Session = Depends(get_db)):
    room = db.query(RoomModel).filter(RoomModel.id == id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Пространство не найдено")
    db.delete(room)
    db.commit()
    return {"detail": "Пространство успешно удалено"}


@app.post("/bookings", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(booking_data: BookingCreate, db: Session = Depends(get_db)):
    room = db.query(RoomModel).filter(RoomModel.id == booking_data.room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Указанное пространство не существует")

    if booking_data.start_time >= booking_data.end_time:
        raise HTTPException(status_code=400, detail="Время начала должно быть раньше времени окончания")

    overlapping = db.query(BookingModel).filter(
        BookingModel.room_id == booking_data.room_id,
        BookingModel.status == "активно",
        BookingModel.start_time < booking_data.end_time,
        BookingModel.end_time > booking_data.start_time
    ).first()

    if overlapping:
        raise HTTPException(status_code=409, detail="Это пространство уже занято на выбранное время")

    db_booking = BookingModel(
        room_id=booking_data.room_id,
        start_time=booking_data.start_time,
        end_time=booking_data.end_time,
        user_name=booking_data.user_name
    )
    db.add(db_booking)
    db.commit()
    db.refresh(db_booking)
    return db_booking


@app.delete("/bookings/{id}")
def cancel_booking(id: int, db: Session = Depends(get_db)):
    booking = db.query(BookingModel).filter(BookingModel.id == id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Бронирование не найдено")

    booking.status = "отменено"
    db.commit()
    return {"detail": "Бронирование успешно отменено"}


@app.get("/rooms/{id}/bookings", response_model=list[BookingResponse])
def get_room_bookings_by_date(id: int, date: date = Query(...), db: Session = Depends(get_db)):
    room = db.query(RoomModel).filter(RoomModel.id == id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Пространство не найдено")

    start_of_day = datetime.combine(date, datetime.min.time())
    end_of_day = datetime.combine(date, datetime.max.time())

    bookings = db.query(BookingModel).filter(
        BookingModel.room_id == id,
        BookingModel.start_time <= end_of_day,
        BookingModel.end_time >= start_of_day
    ).all()

    return bookings
