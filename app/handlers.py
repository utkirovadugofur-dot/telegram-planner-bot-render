from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from app.storage import TaskStorage


router = Router()
storage = TaskStorage()


@router.message(Command("start"))
async def start_command(message: Message) -> None:
    await message.answer(
        "Hi! I am your simple planner bot.\n\n"
        "Use /add Finish report tomorrow 18:00 to save a task.\n"
        "Use /list to see your tasks."
    )


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(
        "Available commands:\n"
        "/add task text - add a task\n"
        "/list - show your tasks\n"
        "/clear - delete all your tasks\n"
        "/help - show this message"
    )


@router.message(Command("add"))
async def add_command(message: Message, command: CommandObject) -> None:
    task_text = (command.args or "").strip()
    if not task_text:
        await message.answer("Usage: /add Finish report tomorrow 18:00")
        return

    task_number = storage.add_task(message.from_user.id, task_text)
    await message.answer(f"Task #{task_number} saved:\n{task_text}")


@router.message(Command("list"))
async def list_command(message: Message) -> None:
    tasks = storage.list_tasks(message.from_user.id)
    if not tasks:
        await message.answer("Your task list is empty.")
        return

    lines = [f"{index}. {task}" for index, task in enumerate(tasks, start=1)]
    await message.answer("Your tasks:\n" + "\n".join(lines))


@router.message(Command("clear"))
async def clear_command(message: Message) -> None:
    deleted_count = storage.clear_tasks(message.from_user.id)
    if deleted_count == 0:
        await message.answer("Your task list is already empty.")
        return

    await message.answer(f"Deleted {deleted_count} task(s).")
