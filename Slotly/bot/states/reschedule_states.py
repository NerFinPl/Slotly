"""FSM-состояния для переноса существующей записи на новую дату/время."""
from aiogram.fsm.state import State, StatesGroup


class RescheduleStates(StatesGroup):
    """Перенос записи переиспользует логику выбора даты/времени из бронирования,
    но живёт в отдельной группе состояний, чтобы не путать с созданием новой записи.
    """

    choosing_date = State()
    choosing_time = State()
    confirming = State()