"""FSM-состояния процесса бронирования записи к мастеру."""
from aiogram.fsm.state import State, StatesGroup


class BookingStates(StatesGroup):
    choosing_master = State()
    choosing_service = State()
    choosing_date = State()
    choosing_time = State()
    entering_phone = State()    
    confirming = State()
    entering_comment = State()
    choosing_payment = State()