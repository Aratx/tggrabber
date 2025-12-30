from aiogram import Bot, Dispatcher, types
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.contrib.middlewares.logging import LoggingMiddleware
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ChatType, ReplyKeyboardRemove
from aiogram.dispatcher.filters import ChatTypeFilter
import asyncio
import logging
import os
import pickle
import re
import sys
import random
import json
from datetime import datetime, timedelta
from telethon import TelegramClient, events
from telethon.tl.types import MessageMediaWebPage, MessageMediaPhoto, MessageMediaDocument
from dotenv import load_dotenv

load_dotenv()

api_id = int(os.getenv('API_ID'))
api_hash = (os.getenv('API_HASH'))
bot_token = (os.getenv('BOT_TOKEN'))
my_id = int(os.getenv('MY_ID'))

# Определение состояния для ожидания ввода ID канала
class ChannelAdding(StatesGroup):
    waiting_for_channel_id = State()

# Определение состояния для добавления канала-получателя
class DestinationChannelAdding(StatesGroup):
    waiting_for_destination_channel_id = State()

# Определение состояния для ожидания нового текста при ручном редактировании
class ManualRewrite(StatesGroup):
    waiting_for_new_text = State()

# Определение состояния для настройки приветствия
class WelcomeSettings(StatesGroup):
    waiting_for_chat_selection = State()
    waiting_for_welcome_text = State()
    waiting_for_rules_link = State()
    waiting_for_useful_links = State()
    waiting_for_admin_contacts = State()

# Определение состояния для добавления рекламного поста
class AdPostAdding(StatesGroup):
    waiting_for_ad_text = State()
    waiting_for_ad_image = State()
    waiting_for_ad_link = State()
    waiting_for_ad_schedule = State()

# Установка настроек логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

editing_message_id = None

moderation_active = True
# Изменяем структуру хранилища для сохранения оригинальных данных Telethon
message_storage = {}  # Формат: {message_id: {'aiogram_message': сообщение, 'telethon_data': данные, 'text': текст}}
moderation_messages = {}  # Для хранения сообщений с кнопками модерации
last_processed_message_id = {}  # Для отслеживания последних обработанных сообщений по каналам

# Словарь для хранения настроек приветствия по чатам
welcome_settings = {}
bot_chats = {}  # Группы, где бот является администратором

# Хранилище для рекламных постов
ad_posts = []  # Список рекламных постов
ad_schedule = {}  # Расписание постинга рекламы
ad_last_posted = {}  # Время последнего поста рекламы для каждого канала
ad_posting_task = None  # Задача для постинга рекламы

client = TelegramClient('myGrab', api_id, api_hash, system_version="4.16.30-vxMAX")
bot = Bot(token=bot_token)
dp = Dispatcher(bot)
dp.middleware.setup(LoggingMiddleware())
storage = MemoryStorage()
dp = Dispatcher(bot, storage=storage)
logger.info("GRAB - Запущен")

# Загрузка сохраненных данных
try:
    with open('channels.pickle', 'rb') as f:
        channels = pickle.load(f)
except FileNotFoundError:
    channels = {}

try:
    with open('destination_channels.pickle', 'rb') as f:
        destination_channels = pickle.load(f)
except FileNotFoundError:
    destination_channels = {}

try:
    with open('channel_mapping.pickle', 'rb') as f:
        channel_mapping = pickle.load(f)
except FileNotFoundError:
    channel_mapping = {}

# Загрузка настроек приветствия
try:
    with open('welcome_settings.pickle', 'rb') as f:
        welcome_settings = pickle.load(f)
except FileNotFoundError:
    welcome_settings = {}

# Загрузка информации о группах, где бот администратор
try:
    with open('bot_chats.pickle', 'rb') as f:
        bot_chats = pickle.load(f)
except FileNotFoundError:
    bot_chats = {}

# Загрузка рекламных постов
try:
    with open('ad_posts.pickle', 'rb') as f:
        ad_posts = pickle.load(f)
except FileNotFoundError:
    ad_posts = []

# Загрузка расписания рекламы
try:
    with open('ad_schedule.pickle', 'rb') as f:
        ad_schedule = pickle.load(f)
except FileNotFoundError:
    ad_schedule = {}

# Загрузка времени последнего поста рекламы
try:
    with open('ad_last_posted.pickle', 'rb') as f:
        ad_last_posted = pickle.load(f)
except FileNotFoundError:
    ad_last_posted = {}

def save_channels():
    with open('channels.pickle', 'wb') as f:
        pickle.dump(channels, f)
    with open('destination_channels.pickle', 'wb') as f:
        pickle.dump(destination_channels, f)
    with open('channel_mapping.pickle', 'wb') as f:
        pickle.dump(channel_mapping, f)

def save_welcome_settings():
    with open('welcome_settings.pickle', 'wb') as f:
        pickle.dump(welcome_settings, f)

def save_bot_chats():
    with open('bot_chats.pickle', 'wb') as f:
        pickle.dump(bot_chats, f)

def save_ad_posts():
    with open('ad_posts.pickle', 'wb') as f:
        pickle.dump(ad_posts, f)

def save_ad_schedule():
    with open('ad_schedule.pickle', 'wb') as f:
        pickle.dump(ad_schedule, f)

def save_ad_last_posted():
    with open('ad_last_posted.pickle', 'wb') as f:
        pickle.dump(ad_last_posted, f)

# Функция для форматирования текста приветствия с переменными
def format_welcome_text(text, user_name, rules_link=None, useful_links=None):
    formatted = text.replace('{{имя}}', user_name)
    if rules_link:
        formatted = formatted.replace('{{ссылка на правила}}', rules_link)
    if useful_links:
        formatted = formatted.replace('{{полезные ссылки}}', useful_links)
    return formatted

# Отправка уведомления в Telegram чат
async def send_notification(message):
    chat_id = my_id 
    await bot.send_message(chat_id, message)

bot_id = int(bot_token.split(':')[0])

# Вспомогательная функция для отображения меню настроек чата
async def show_chat_settings_menu(user_id, chat_id):
    """Отображает меню настроек для конкретного чата"""
    # Получаем информацию о чате
    try:
        chat = await bot.get_chat(chat_id)
        chat_title = chat.title
    except:
        chat_title = f"Чат {chat_id}"
    
    # Проверяем существование настроек
    if chat_id not in welcome_settings:
        welcome_settings[chat_id] = {
            'enabled': False,
            'chat_title': chat_title,
            'welcome_text': 'Добро пожаловать, {{имя}}! 👋\n\nОзнакомьтесь с нашими правилами: {{ссылка на правила}}\n\nПолезные материалы: {{полезные ссылки}}',
            'rules_link': 'Правила пока не настроены',
            'useful_links': 'Ссылки пока не добавлены',
            'show_admin_button': True,
            'admin_contacts': 'Свяжитесь с @username для помощи'
        }
        save_welcome_settings()
    
    settings = welcome_settings[chat_id]
    status = "✅ Включено" if settings['enabled'] else "❌ Выключено"
    admin_button = "✅ Показана" if settings['show_admin_button'] else "❌ Скрыта"
    
    # Создаем клавиатуру управления для конкретного чата
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("Включить/выключить", callback_data=f'toggle_welcome_{chat_id}'),
        InlineKeyboardButton("Изменить текст", callback_data=f'edit_welcome_text_{chat_id}')
    )
    keyboard.add(
        InlineKeyboardButton("Изменить правила", callback_data=f'edit_rules_{chat_id}'),
        InlineKeyboardButton("Изменить ссылки", callback_data=f'edit_links_{chat_id}')
    )
    keyboard.add(
        InlineKeyboardButton("Кнопка админов", callback_data=f'toggle_admin_{chat_id}'),
        InlineKeyboardButton("Контакты админов", callback_data=f'edit_admin_contacts_{chat_id}')
    )
    keyboard.add(
        InlineKeyboardButton("Показать настройки", callback_data=f'show_settings_{chat_id}'),
        InlineKeyboardButton("Тестовое приветствие", callback_data=f'test_welcome_{chat_id}')
    )
    keyboard.add(InlineKeyboardButton("Назад", callback_data='welcome_menu'))
    
    message_text = (
        f"Настройки приветствия для: {chat_title}\n\n"
        f"Статус: {status}\n"
        f"Кнопка админов: {admin_button}\n\n"
        f"Текущий текст:\n{settings['welcome_text'][:100]}..."
    )
    
    await bot.send_message(user_id, message_text, reply_markup=keyboard)

# Обработчик новых участников
@dp.message_handler(ChatTypeFilter([ChatType.GROUP, ChatType.SUPERGROUP]), content_types=types.ContentType.NEW_CHAT_MEMBERS)
async def on_user_joined(message: types.Message):
    chat_id = message.chat.id
    
    # Проверяем, включено ли приветствие для этого чата
    if chat_id in welcome_settings and welcome_settings[chat_id].get('enabled', False):
        settings = welcome_settings[chat_id]
        
        for new_member in message.new_chat_members:
            # Пропускаем самого бота, если он был добавлен
            if new_member.id == bot.id:
                # Добавляем чат в список для управления
                if chat_id not in bot_chats:
                    bot_chats[chat_id] = message.chat.title
                    save_bot_chats()
                continue
            
            user_name = new_member.first_name
            if new_member.last_name:
                user_name = f"{user_name} {new_member.last_name}"
            
            # Форматируем текст приветствия
            welcome_text = format_welcome_text(
                settings['welcome_text'],
                user_name,
                settings.get('rules_link'),
                settings.get('useful_links')
            )
            
            # Создаем клавиатуру с кнопкой "Контакты админов"
            keyboard = None
            if settings.get('show_admin_button', False):
                keyboard = InlineKeyboardMarkup()
                keyboard.add(InlineKeyboardButton("Контакты админов", callback_data=f'admin_contacts_{chat_id}'))
            
            # Отправляем приветствие
            await message.answer(welcome_text, reply_markup=keyboard)

# Обработчик кнопки "Контакты админов"
@dp.callback_query_handler(lambda c: c.data and c.data.startswith('admin_contacts_'))
async def admin_contacts_handler(callback_query: types.CallbackQuery):
    chat_id = int(callback_query.data.split('_')[2])
    
    if chat_id in welcome_settings and 'admin_contacts' in welcome_settings[chat_id]:
        admin_info = welcome_settings[chat_id]['admin_contacts']
        await bot.answer_callback_query(callback_query.id)
        await bot.send_message(
            callback_query.message.chat.id,
            f"Контакты администраторов:\n{admin_info}",
            reply_to_message_id=callback_query.message.message_id
        )
    else:
        await bot.answer_callback_query(
            callback_query.id,
            "Контакты администраторов не настроены",
            show_alert=True
        )

# Обработка выключения модерации
@dp.callback_query_handler(lambda c: c.data == 'moderation_off')
async def process_moderation_off(callback_query: types.CallbackQuery):
    global moderation_active
    moderation_active = False
    await bot.answer_callback_query(callback_query.id, "Модерация выключена.")

@dp.callback_query_handler(lambda c: c.data.startswith('send_'))
async def process_send(callback_query: types.CallbackQuery):
    message_id = int(callback_query.data.split('_')[1])

    if message_id in message_storage:
        stored_data = message_storage[message_id]

        # Извлечение ID канала из текста сообщения с клавиатуры модерации
        match = re.search(r'ID (-?\d+)', callback_query.message.text)
        if match:
            destination_channel_id = int(match.group(1))
        else:
            # Обработка ошибки: ID канала не найден
            await bot.answer_callback_query(callback_query.id, "Ошибка: ID канала не найден.")
            return

        if isinstance(stored_data['aiogram_message'], list):  # Обработка альбома
            # Для альбома берем текст из хранилища
            caption = stored_data.get('text', '')
            
            # Отправляем альбом в канал-получатель
            if 'telethon_data' in stored_data and 'media_list' in stored_data['telethon_data']:
                media_list = stored_data['telethon_data']['media_list']
                await client.send_file(destination_channel_id, media_list, caption=caption)

            # Удаление сообщений из чата бота
            for msg in stored_data['aiogram_message']:
                await bot.delete_message(callback_query.message.chat.id, msg.message_id)
        else:  # Обработка одиночного сообщения
            # Отправка сообщения на канал с извлеченным ID
            text = stored_data.get('text', '')
            
            if 'telethon_data' in stored_data and 'media' in stored_data['telethon_data']:
                media = stored_data['telethon_data']['media']
                if media:
                    await client.send_file(destination_channel_id, media, caption=text)
                else:
                    await client.send_message(destination_channel_id, text)
            else:
                await client.send_message(destination_channel_id, text)

            # Удаление сообщения из чата бота
            await bot.delete_message(callback_query.message.chat.id, stored_data['aiogram_message'].message_id)

        # Удаляем сообщение с кнопками модерации
        await bot.delete_message(callback_query.message.chat.id, callback_query.message.message_id)
        
        # Очищаем хранилище
        if message_id in message_storage:
            del message_storage[message_id]
        if message_id in moderation_messages:
            del moderation_messages[message_id]
            
        await bot.answer_callback_query(callback_query.id, "Сообщение(я) отправлено(ы) и удалено(ы).")
    else:
        await bot.answer_callback_query(callback_query.id, "Ошибка: Сообщение не найдено.")

@dp.callback_query_handler(lambda c: c.data.startswith('decline_'))
async def process_decline(callback_query: types.CallbackQuery):
    message_id = int(callback_query.data.split('_')[1])

    if message_id in message_storage:
        try:
            stored_data = message_storage[message_id]
            
            if isinstance(stored_data['aiogram_message'], list):  # Если это альбом
                for msg in stored_data['aiogram_message']:
                    await bot.delete_message(callback_query.message.chat.id, msg.message_id)
            else:  # Если это одиночное сообщение
                await bot.delete_message(callback_query.message.chat.id, stored_data['aiogram_message'].message_id)
            
            # Удаляем запись из хранилищ
            if message_id in message_storage:
                del message_storage[message_id]
            if message_id in moderation_messages:
                del moderation_messages[message_id]

            # Дополнительно удаляем модерационное сообщение
            await bot.delete_message(callback_query.message.chat.id, callback_query.message.message_id)

            await bot.answer_callback_query(callback_query.id, "Сообщение отклонено и удалено.")
        except Exception as e:
            await bot.answer_callback_query(callback_query.id, f"Ошибка удаления сообщения: {e}")
    else:
        await bot.answer_callback_query(callback_query.id, "Ошибка: Сообщение не найдено для удаления.")

async def get_destination_channel_info(destination_channel_id):
    destination_channel = await client.get_entity(destination_channel_id)
    if destination_channel:
        return destination_channel.title, destination_channel_id
    else:
        return f"Канал с ID {destination_channel_id}", destination_channel_id

@client.on(events.NewMessage(chats=channels))
async def my_event_handler(event):
    if event.message.grouped_id:
        return

    # Проверяем, не обрабатывали ли мы уже это сообщение
    message_key = f"{event.chat_id}_{event.message.id}"
    if message_key in last_processed_message_id:
        return
    
    # Сохраняем ключ обработанного сообщения
    last_processed_message_id[message_key] = event.message.date
    
    # Очищаем старые записи (оставляем только последние 100)
    if len(last_processed_message_id) > 100:
        # Удаляем самые старые записи
        oldest_keys = sorted(last_processed_message_id.items(), key=lambda x: x[1])[:50]
        for key, _ in oldest_keys:
            del last_processed_message_id[key]

    original_text = event.message.text
    # ИСПРАВЛЕНО: используем оригинальный текст без замен
    updated_text = original_text

    if moderation_active:
        try:
            # Отправляем только текст на модерацию
            sent_message = await bot.send_message(my_id, updated_text)
            
            if sent_message:
                # Сохраняем в хранилище
                message_storage[sent_message.message_id] = {
                    'aiogram_message': sent_message,
                    'telethon_data': {
                        'media': event.message.media,
                        'original_event': event.message
                    },
                    'text': updated_text,
                    'channel_id': event.chat_id
                }
                
                moderation_keyboard = InlineKeyboardMarkup(row_width=2).add(
                    InlineKeyboardButton("Отправить", callback_data=f'send_{sent_message.message_id}'),
                    InlineKeyboardButton("Отклонить", callback_data=f'decline_{sent_message.message_id}'),
                    InlineKeyboardButton("Редактировать текст", callback_data=f'rewrite_{sent_message.message_id}')
                )
                
                # Получаем информацию о канале из файла
                destination_channel_id = channel_mapping.get(event.chat_id, None)
                if destination_channel_id is not None:
                    destination_channel_title, _ = await get_destination_channel_info(destination_channel_id)
                    moderation_msg = await bot.send_message(
                        my_id, 
                        f"Выберите действие ({destination_channel_title} - ID {destination_channel_id}):", 
                        reply_markup=moderation_keyboard
                    )
                    moderation_messages[sent_message.message_id] = moderation_msg
        except Exception as e:
            logger.error(f"Ошибка при отправке сообщения на модерацию: {str(e)}")
        return

    # Если модерация выключена - отправляем напрямую
    for source_channel_id, destination_channel_id in channel_mapping.items():
        if event.chat_id == source_channel_id:
            try:
                if event.message.media:
                    if isinstance(event.message.media, MessageMediaWebPage):
                        webpage_url = event.message.media.webpage.url
                        updated_text_with_url = f"{updated_text}\n\n{webpage_url}" if updated_text else webpage_url
                        await client.send_message(destination_channel_id, updated_text_with_url)
                    else:
                        await client.send_file(destination_channel_id, event.message.media, caption=updated_text)
                else:
                    await client.send_message(destination_channel_id, updated_text)

                logger.info(f"Сообщение переслано: {original_text} из канала {source_channel_id} в канал {destination_channel_id}")
            except Exception as e:
                logger.error(f"Ошибка при отправке сообщения: {str(e)}")

@client.on(events.Album(chats=channels))
async def album_event_handler(event):
    # Проверяем, не обрабатывали ли мы уже этот альбом
    album_key = f"{event.chat_id}_album_{event.messages[0].grouped_id}"
    if album_key in last_processed_message_id:
        return
    
    # Сохраняем ключ обработанного альбома
    last_processed_message_id[album_key] = event.messages[0].date
    
    grouped_media = event.messages
    updated_texts = []
    media_list = []

    for message in grouped_media:
        original_text = message.text
        # ИСПРАВЛЕНО: используем оригинальный текст без замен
        updated_text = original_text
        updated_texts.append(updated_text)
        media_list.append(message.media)

    updated_caption = "\n".join([text for text in updated_texts if text])

    if moderation_active:
        try:
            # Отправляем только текст на модерацию
            sent_message = await bot.send_message(my_id, updated_caption)
            
            if sent_message:
                # Сохраняем в хранилище
                message_storage[sent_message.message_id] = {
                    'aiogram_message': [sent_message],  # Список из одного сообщения
                    'telethon_data': {
                        'media_list': media_list,
                        'original_event': event.messages
                    },
                    'text': updated_caption,
                    'channel_id': event.chat_id,
                    'is_album': True
                }

                # Получаем информацию о канале из файла
                destination_channel_id = channel_mapping[event.chat_id]
                destination_channel_title, destination_channel_id = await get_destination_channel_info(destination_channel_id)
                
                # Отправка кнопок после сообщения
                moderation_keyboard = InlineKeyboardMarkup(row_width=2).add(
                    InlineKeyboardButton("Отправить", callback_data=f'send_{sent_message.message_id}'),
                    InlineKeyboardButton("Отклонить", callback_data=f'decline_{sent_message.message_id}'),
                    InlineKeyboardButton("Редактировать текст", callback_data=f'rewrite_{sent_message.message_id}')
                )
                moderation_msg = await bot.send_message(
                    my_id, 
                    f"Выберите действие ({destination_channel_title} - ID {destination_channel_id}):", 
                    reply_markup=moderation_keyboard
                )
                moderation_messages[sent_message.message_id] = moderation_msg
        except Exception as e:
            logger.error(f"Ошибка при отправке альбома на модерацию: {str(e)}")
        return

    # Если модерация выключена - отправляем напрямую
    for source_channel_id, destination_channel_id in channel_mapping.items():
        # Проверяем, что альбом пришел из нужного исходного канала
        if event.chat_id == source_channel_id:
            try:
                await client.send_file(destination_channel_id, media_list, caption=updated_caption)
                logger.info(f"Альбом переслан: {updated_caption}")
            except Exception as e:
                logger.error(f"Ошибка при отправке альбома: {str(e)}")

@dp.callback_query_handler(lambda c: c.data.startswith('rewrite_'))
async def process_rewrite(callback_query: types.CallbackQuery, state: FSMContext):
    message_id = int(callback_query.data.split('_')[1])
    
    if message_id in message_storage:
        # Сохраняем ID сообщения для редактирования
        async with state.proxy() as data:
            data['message_id_to_edit'] = message_id
        
        # Переходим в состояние ожидания нового текста
        await ManualRewrite.waiting_for_new_text.set()
        
        # Запрашиваем новый текст
        await bot.send_message(
            callback_query.message.chat.id,
            f"Введите новый текст для сообщения {message_id}. Отправьте текст, который должен заменить текущий.\n\nДля отмены введите /cancel",
            reply_markup=ReplyKeyboardRemove()
        )
        
        await bot.answer_callback_query(callback_query.id, "Ожидаю новый текст...")
    else:
        await bot.answer_callback_query(callback_query.id, "Сообщение не найдено.")

@dp.callback_query_handler(lambda c: c.data == 'cancel_rewrite', state=ManualRewrite.waiting_for_new_text)
async def cancel_rewrite(callback_query: types.CallbackQuery, state: FSMContext):
    await state.finish()
    await bot.answer_callback_query(callback_query.id, "Редактирование отменено.")
    await bot.delete_message(callback_query.message.chat.id, callback_query.message.message_id)

# Обработчик команды /cancel для ManualRewrite
@dp.message_handler(commands=['cancel'], state=ManualRewrite.waiting_for_new_text)
async def cancel_manual_rewrite(message: types.Message, state: FSMContext):
    await state.finish()
    await message.reply("❌ Редактирование текста отменено.", reply_markup=ReplyKeyboardRemove())

@dp.message_handler(state=ManualRewrite.waiting_for_new_text, content_types=types.ContentTypes.TEXT)
async def process_new_text(message: types.Message, state: FSMContext):
    async with state.proxy() as data:
        message_id_to_edit = data['message_id_to_edit']
    
    if message_id_to_edit in message_storage:
        stored_data = message_storage[message_id_to_edit]
        new_text = message.text
        
        try:
            bot_message = stored_data['aiogram_message']
            if isinstance(bot_message, list):  # Обработка альбома
                # Редактируем первый элемент альбома (где находится текст)
                await bot.edit_message_text(
                    new_text,
                    chat_id=message.chat.id,
                    message_id=bot_message[0].message_id
                )
                # Обновляем текст в хранилище
                stored_data['text'] = new_text
            else:  # Обработка одиночного сообщения
                # Для текстовых сообщений редактируем текст
                await bot.edit_message_text(
                    new_text,
                    chat_id=message.chat.id,
                    message_id=bot_message.message_id
                )
                stored_data['text'] = new_text
            
            # НЕМЕДЛЕННАЯ ОТПРАВКА ПОСЛЕ РЕДАКТИРОВАНИЯ
            await send_edited_post_immediately(message_id_to_edit, stored_data)
            
            await message.reply(f"✅ Текст сообщения {message_id_to_edit} успешно изменен и отправлен.", reply_markup=ReplyKeyboardRemove())
            logger.info(f"Текст сообщения {message_id_to_edit} изменен и отправлен.")
            
        except Exception as e:
            await message.reply(f"❌ Ошибка при редактировании сообщения: {e}", reply_markup=ReplyKeyboardRemove())
            logger.error(f"Ошибка при редактировании сообщения {message_id_to_edit}: {e}")
    else:
        await message.reply("❌ Сообщение для редактирования не найдено.", reply_markup=ReplyKeyboardRemove())
    
    await state.finish()

async def send_edited_post_immediately(message_id, stored_data):
    """Немедленно отправляет отредактированный пост в канал-получатель"""
    try:
        # Извлекаем ID канала-получателя
        destination_channel_id = None
        if 'channel_id' in stored_data:
            source_channel_id = stored_data['channel_id']
            destination_channel_id = channel_mapping.get(source_channel_id)
        
        if not destination_channel_id:
            # Если не нашли в маппинге, ищем в moderation_messages
            if message_id in moderation_messages:
                moderation_msg = moderation_messages[message_id]
                match = re.search(r'ID (-?\d+)', moderation_msg.text)
                if match:
                    destination_channel_id = int(match.group(1))
        
        if not destination_channel_id:
            logger.error(f"Не найден канал-получатель для сообщения {message_id}")
            return
        
        text = stored_data.get('text', '')
        
        if 'telethon_data' in stored_data:
            telethon_data = stored_data['telethon_data']
            
            if 'is_album' in stored_data and stored_data['is_album']:
                # Отправляем альбом
                if 'media_list' in telethon_data:
                    media_list = telethon_data['media_list']
                    await client.send_file(destination_channel_id, media_list, caption=text)
            else:
                # Отправляем одиночное сообщение
                if 'media' in telethon_data and telethon_data['media']:
                    media = telethon_data['media']
                    await client.send_file(destination_channel_id, media, caption=text)
                else:
                    await client.send_message(destination_channel_id, text)
        
        # Удаляем сообщение с кнопками модерации
        if message_id in moderation_messages:
            moderation_msg = moderation_messages[message_id]
            await bot.delete_message(moderation_msg.chat.id, moderation_msg.message_id)
        
        # Удаляем сообщение из чата бота
        bot_message = stored_data['aiogram_message']
        if isinstance(bot_message, list):
            for msg in bot_message:
                await bot.delete_message(msg.chat.id, msg.message_id)
        else:
            await bot.delete_message(bot_message.chat.id, bot_message.message_id)
        
        # Очищаем хранилище
        if message_id in message_storage:
            del message_storage[message_id]
        if message_id in moderation_messages:
            del moderation_messages[message_id]
            
        logger.info(f"Отредактированное сообщение {message_id} отправлено в канал {destination_channel_id}")
        
    except Exception as e:
        logger.error(f"Ошибка при отправке отредактированного поста: {e}")

# Функция для создания клавиатуры с меню
def create_menu_keyboard():
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("Помощь", callback_data='help'))
    keyboard.add(InlineKeyboardButton("Настройки приветствия", callback_data='welcome_menu'))
    keyboard.add(InlineKeyboardButton("Добавить канал", callback_data='add_channel'))
    keyboard.add(InlineKeyboardButton("Удалить канал", callback_data='remove_channel'))
    keyboard.add(InlineKeyboardButton("Показать список каналов", callback_data='list_channels'))
    keyboard.add(InlineKeyboardButton("Добавить канал-получатель", callback_data='add_destination_channel'))
    keyboard.add(InlineKeyboardButton("Удалить канал-получатель", callback_data='remove_destination_channel'))
    keyboard.add(InlineKeyboardButton("Показать список каналов-получателей", callback_data='list_destination_channels'))
    keyboard.add(InlineKeyboardButton("Установить соответствие между каналами", callback_data='set_channel_mapping'))
    keyboard.add(InlineKeyboardButton("Показать соответствия", callback_data='show_mapping'))
    keyboard.add(InlineKeyboardButton("Удалить соответствие каналов", callback_data='remove_mapping'))
    keyboard.add(InlineKeyboardButton("Отправить последние сообщения", callback_data='last_messages'))
    keyboard.add(InlineKeyboardButton("Перезагрузить бота", callback_data='restart_bot'))
    
    # Кнопки для управления рекламой
    keyboard.add(InlineKeyboardButton("📢 Управление рекламой", callback_data='ad_management'))
    
    # Меняем текст кнопки "Модерация" в зависимости от статуса модерации
    moderation_text = "Модерация: выкл" if moderation_active else "Модерация: вкл"
    keyboard.add(InlineKeyboardButton(moderation_text, callback_data='toggle_moderation'))

    return keyboard

# Меню настроек приветствия
@dp.callback_query_handler(lambda c: c.data == 'welcome_menu')
async def welcome_menu_handler(callback_query: types.CallbackQuery):
    keyboard = InlineKeyboardMarkup(row_width=1)
    
    # Показываем только группы, где бот администратор
    if bot_chats:
        for chat_id, chat_title in bot_chats.items():
            status = "✅" if chat_id in welcome_settings and welcome_settings[chat_id].get('enabled', False) else "❌"
            keyboard.add(InlineKeyboardButton(f"{status} {chat_title}", callback_data=f'welcome_chat_{chat_id}'))
    else:
        keyboard.add(InlineKeyboardButton("Бот не добавлен ни в одну группу", callback_data='none'))
    
    keyboard.add(InlineKeyboardButton("🆕 Добавить группу вручную", callback_data='add_chat_manually'))
    keyboard.add(InlineKeyboardButton("Назад", callback_data='back_to_main'))
    
    await bot.edit_message_text(
        "Выберите группу для настройки приветствия:",
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        reply_markup=keyboard
    )
    await bot.answer_callback_query(callback_query.id)

# Обработчик выбора чата
@dp.callback_query_handler(lambda c: c.data.startswith('welcome_chat_'))
async def welcome_chat_handler(callback_query: types.CallbackQuery):
    chat_id = int(callback_query.data.split('_')[2])
    await show_chat_settings_menu(callback_query.from_user.id, chat_id)
    await bot.answer_callback_query(callback_query.id)

# Обработчики кнопок управления для каждого чата
@dp.callback_query_handler(lambda c: c.data.startswith('toggle_welcome_'))
async def toggle_welcome_handler(callback_query: types.CallbackQuery):
    chat_id = int(callback_query.data.split('_')[2])
    
    if chat_id in welcome_settings:
        welcome_settings[chat_id]['enabled'] = not welcome_settings[chat_id]['enabled']
        save_welcome_settings()
        
        status = "включено" if welcome_settings[chat_id]['enabled'] else "выключено"
        await bot.answer_callback_query(callback_query.id, f"Приветствие {status}")
        # Обновляем сообщение
        await welcome_chat_handler(callback_query)
    else:
        await bot.answer_callback_query(callback_query.id, "Ошибка: чат не найден")

@dp.callback_query_handler(lambda c: c.data.startswith('edit_welcome_text_'))
async def edit_welcome_text_handler(callback_query: types.CallbackQuery, state: FSMContext):
    chat_id = int(callback_query.data.split('_')[3])
    
    await WelcomeSettings.waiting_for_welcome_text.set()
    async with state.proxy() as data:
        data['chat_id'] = chat_id
        data['user_id'] = callback_query.from_user.id
    
    await bot.send_message(
        callback_query.from_user.id,
        "Введите новый текст приветствия. Вы можете использовать переменные:\n"
        "{{имя}} - имя пользователя\n"
        "{{ссылка на правила}} - ссылка на правила\n"
        "{{полезные ссылки}} - полезные ссылки\n\n"
        "Текущий текст:\n" + welcome_settings.get(chat_id, {}).get('welcome_text', 'Не настроено') + 
        "\n\nДля отмены введите /cancel",
        reply_markup=ReplyKeyboardRemove()
    )
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data.startswith('edit_rules_'))
async def edit_rules_handler(callback_query: types.CallbackQuery, state: FSMContext):
    chat_id = int(callback_query.data.split('_')[2])
    
    await WelcomeSettings.waiting_for_rules_link.set()
    async with state.proxy() as data:
        data['chat_id'] = chat_id
        data['user_id'] = callback_query.from_user.id
    
    await bot.send_message(
        callback_query.from_user.id,
        "Введите ссылку на правила или текст правил:\n\n"
        "Текущие правила:\n" + welcome_settings.get(chat_id, {}).get('rules_link', 'Не настроено') +
        "\n\nДля отмены введите /cancel",
        reply_markup=ReplyKeyboardRemove()
    )
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data.startswith('edit_links_'))
async def edit_links_handler(callback_query: types.CallbackQuery, state: FSMContext):
    chat_id = int(callback_query.data.split('_')[2])
    
    await WelcomeSettings.waiting_for_useful_links.set()
    async with state.proxy() as data:
        data['chat_id'] = chat_id
        data['user_id'] = callback_query.from_user.id
    
    await bot.send_message(
        callback_query.from_user.id,
        "Введите полезные ссылки:\n\n"
        "Текущие ссылки:\n" + welcome_settings.get(chat_id, {}).get('useful_links', 'Не настроено') +
        "\n\nДля отмены введите /cancel",
        reply_markup=ReplyKeyboardRemove()
    )
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data.startswith('toggle_admin_'))
async def toggle_admin_handler(callback_query: types.CallbackQuery):
    chat_id = int(callback_query.data.split('_')[2])
    
    if chat_id in welcome_settings:
        welcome_settings[chat_id]['show_admin_button'] = not welcome_settings[chat_id].get('show_admin_button', True)
        save_welcome_settings()
        
        status = "показана" if welcome_settings[chat_id]['show_admin_button'] else "скрыта"
        await bot.answer_callback_query(callback_query.id, f"Кнопка админов {status}")
        await welcome_chat_handler(callback_query)
    else:
        await bot.answer_callback_query(callback_query.id, "Ошибка: чат не найден")

@dp.callback_query_handler(lambda c: c.data.startswith('edit_admin_contacts_'))
async def edit_admin_contacts_handler(callback_query: types.CallbackQuery, state: FSMContext):
    chat_id = int(callback_query.data.split('_')[3])
    
    await WelcomeSettings.waiting_for_admin_contacts.set()
    async with state.proxy() as data:
        data['chat_id'] = chat_id
        data['user_id'] = callback_query.from_user.id
    
    await bot.send_message(
        callback_query.from_user.id,
        "Введите контакты администраторов:\n\n"
        "Текущие контакты:\n" + welcome_settings.get(chat_id, {}).get('admin_contacts', 'Не настроено') +
        "\n\nДля отмены введите /cancel",
        reply_markup=ReplyKeyboardRemove()
    )
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data.startswith('show_settings_'))
async def show_settings_handler(callback_query: types.CallbackQuery):
    chat_id = int(callback_query.data.split('_')[2])
    
    if chat_id in welcome_settings:
        settings = welcome_settings[chat_id]
        status = "✅ Включено" if settings['enabled'] else "❌ Выключено"
        admin_button = "✅ Показана" if settings['show_admin_button'] else "❌ Скрыта"
        
        message_text = (
            f"Настройки приветствия для: {settings.get('chat_title', f'Чат {chat_id}')}\n\n"
            f"Статус: {status}\n"
            f"Кнопка админов: {admin_button}\n\n"
            f"Текст приветствия:\n{settings['welcome_text']}\n\n"
            f"Правила:\n{settings['rules_link']}\n\n"
            f"Полезные ссылки:\n{settings['useful_links']}\n\n"
            f"Контакты админов:\n{settings['admin_contacts']}"
        )
    else:
        message_text = "Настройки для этого чата не найдены."
    
    await bot.send_message(callback_query.from_user.id, message_text)
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data.startswith('test_welcome_'))
async def test_welcome_handler(callback_query: types.CallbackQuery):
    chat_id = int(callback_query.data.split('_')[2])
    
    if chat_id in welcome_settings and welcome_settings[chat_id].get('enabled', False):
        settings = welcome_settings[chat_id]
        
        # Тестовое приветствие с именем "ТестовыйПользователь"
        welcome_text = format_welcome_text(
            settings['welcome_text'],
            "ТестовыйПользователь",
            settings.get('rules_link'),
            settings.get('useful_links')
        )
        
        # Создаем клавиатуру для теста
        keyboard = None
        if settings.get('show_admin_button', False):
            keyboard = InlineKeyboardMarkup()
            keyboard.add(InlineKeyboardButton("Контакты админов", callback_data=f'admin_contacts_{chat_id}'))
        
        await bot.send_message(
            callback_query.from_user.id,
            f"Тестовое приветствие для чата {settings.get('chat_title', f'Чат {chat_id}')}:\n\n{welcome_text}",
            reply_markup=keyboard
        )
        await bot.answer_callback_query(callback_query.id, "Тестовое приветствие отправлено")
    else:
        await bot.answer_callback_query(callback_query.id, "Приветствие выключено или не настроено")

# Обработчики состояний для ввода текста
@dp.message_handler(state=WelcomeSettings.waiting_for_welcome_text)
async def process_welcome_text(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_welcome_edit(message, state)
        return
        
    async with state.proxy() as data:
        chat_id = data['chat_id']
        user_id = data['user_id']
    
    if chat_id not in welcome_settings:
        welcome_settings[chat_id] = {}
    
    welcome_settings[chat_id]['welcome_text'] = message.text
    save_welcome_settings()
    
    await message.reply("✅ Текст приветствия сохранен!", reply_markup=ReplyKeyboardRemove())
    await state.finish()
    
    # Возвращаемся к меню настроек чата
    await show_chat_settings_menu(user_id, chat_id)

@dp.message_handler(state=WelcomeSettings.waiting_for_rules_link)
async def process_rules_text(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_welcome_edit(message, state)
        return
        
    async with state.proxy() as data:
        chat_id = data['chat_id']
        user_id = data['user_id']
    
    if chat_id not in welcome_settings:
        welcome_settings[chat_id] = {}
    
    welcome_settings[chat_id]['rules_link'] = message.text
    save_welcome_settings()
    
    await message.reply("✅ Правила сохранены!", reply_markup=ReplyKeyboardRemove())
    await state.finish()
    
    # Возвращаемся к меню настроек чата
    await show_chat_settings_menu(user_id, chat_id)

@dp.message_handler(state=WelcomeSettings.waiting_for_useful_links)
async def process_links_text(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_welcome_edit(message, state)
        return
        
    async with state.proxy() as data:
        chat_id = data['chat_id']
        user_id = data['user_id']
    
    if chat_id not in welcome_settings:
        welcome_settings[chat_id] = {}
    
    welcome_settings[chat_id]['useful_links'] = message.text
    save_welcome_settings()
    
    await message.reply("✅ Полезные ссылки сохранены!", reply_markup=ReplyKeyboardRemove())
    await state.finish()
    
    # Возвращаемся к меню настроек чата
    await show_chat_settings_menu(user_id, chat_id)

@dp.message_handler(state=WelcomeSettings.waiting_for_admin_contacts)
async def process_admin_contacts_text(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_welcome_edit(message, state)
        return
        
    async with state.proxy() as data:
        chat_id = data['chat_id']
        user_id = data['user_id']
    
    if chat_id not in welcome_settings:
        welcome_settings[chat_id] = {}
    
    welcome_settings[chat_id]['admin_contacts'] = message.text
    save_welcome_settings()
    
    await message.reply("✅ Контакты администраторов сохранены!", reply_markup=ReplyKeyboardRemove())
    await state.finish()
    
    # Возвращаемся к меню настроек чата
    await show_chat_settings_menu(user_id, chat_id)

# Обработчик отмены для всех состояний приветствия
@dp.message_handler(commands=['cancel'], state=WelcomeSettings)
async def cancel_welcome_edit(message: types.Message, state: FSMContext):
    await state.finish()
    await message.reply("❌ Редактирование отменено.", reply_markup=ReplyKeyboardRemove())
    
    # Показываем главное меню приветствия
    keyboard = InlineKeyboardMarkup(row_width=1)
    
    if bot_chats:
        for chat_id, chat_title in bot_chats.items():
            status = "✅" if chat_id in welcome_settings and welcome_settings[chat_id].get('enabled', False) else "❌"
            keyboard.add(InlineKeyboardButton(f"{status} {chat_title}", callback_data=f'welcome_chat_{chat_id}'))
    else:
        keyboard.add(InlineKeyboardButton("Бот не добавлен ни в одну группу", callback_data='none'))
    
    keyboard.add(InlineKeyboardButton("🆕 Добавить группу вручную", callback_data='add_chat_manually'))
    keyboard.add(InlineKeyboardButton("Назад", callback_data='back_to_main'))
    
    await message.reply("Выберите группу для настройки приветствия:", reply_markup=keyboard)

# Обработчик кнопки "Назад" в меню
@dp.callback_query_handler(lambda c: c.data == 'back_to_main')
async def back_to_main_handler(callback_query: types.CallbackQuery):
    await bot.edit_message_text(
        "Главное меню:",
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        reply_markup=create_menu_keyboard()
    )
    await bot.answer_callback_query(callback_query.id)

# Обработчик добавления чата вручную
@dp.callback_query_handler(lambda c: c.data == 'add_chat_manually')
async def add_chat_manually_handler(callback_query: types.CallbackQuery, state: FSMContext):
    await WelcomeSettings.waiting_for_chat_selection.set()
    await bot.send_message(
        callback_query.from_user.id,
        "Введите ID чата для добавления (например: -1001234567890):\n\n"
        "Как получить ID чата:\n"
        "1. Добавьте бота @username_to_id_bot в чат\n"
        "2. Отправьте команду /id\n"
        "3. Скопируйте цифры после 'Chat ID:'\n\n"
        "Для отмены введите /cancel",
        reply_markup=ReplyKeyboardRemove()
    )
    await bot.answer_callback_query(callback_query.id)

@dp.message_handler(state=WelcomeSettings.waiting_for_chat_selection)
async def process_chat_id(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_welcome_edit(message, state)
        return
        
    try:
        chat_id = int(message.text)
        
        # Проверяем, что бот находится в этом чате
        try:
            chat_member = await bot.get_chat_member(chat_id, bot.id)
            if chat_member.status in ['administrator', 'creator']:
                chat = await bot.get_chat(chat_id)
                bot_chats[chat_id] = chat.title
                save_bot_chats()
                
                await message.reply(f"✅ Чат '{chat.title}' добавлен для управления!", reply_markup=ReplyKeyboardRemove())
                
                # Создаем начальные настройки
                if chat_id not in welcome_settings:
                    welcome_settings[chat_id] = {
                        'enabled': False,
                        'chat_title': chat.title,
                        'welcome_text': 'Добро пожаловать, {{имя}}! 👋\n\nОзнакомьтесь с нашими правилами: {{ссылка на правила}}\n\nПолезные материалы: {{полезные ссылки}}',
                        'rules_link': 'Правила пока не настроены',
                        'useful_links': 'Ссылки пока не добавлены',
                        'show_admin_button': True,
                        'admin_contacts': 'Свяжитесь с администраторами для помощи'
                    }
                    save_welcome_settings()
                    
                # Показываем настройки для этого чата
                await show_chat_settings_menu(message.from_user.id, chat_id)
            else:
                await message.reply("❌ Бот не является администратором в этом чате!", reply_markup=ReplyKeyboardRemove())
        except Exception as e:
            await message.reply(f"❌ Ошибка: {str(e)}\nУбедитесь, что бот добавлен в чат и является администратором.", reply_markup=ReplyKeyboardRemove())
    
    except ValueError:
        await message.reply("❌ Неверный формат ID. Введите числовой ID чата (например: -1001234567890)", reply_markup=ReplyKeyboardRemove())
    
    await state.finish()

# Меню управления рекламой
@dp.callback_query_handler(lambda c: c.data == 'ad_management')
async def ad_management_menu(callback_query: types.CallbackQuery):
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("Добавить рекламный пост", callback_data='add_ad_post'),
        InlineKeyboardButton("Показать все посты", callback_data='list_ad_posts')
    )
    keyboard.add(
        InlineKeyboardButton("Удалить рекламный пост", callback_data='delete_ad_post'),
        InlineKeyboardButton("Настроить расписание", callback_data='ad_schedule_settings')
    )
    keyboard.add(
        InlineKeyboardButton("Включить/выключить автопостинг", callback_data='toggle_ad_posting'),
        InlineKeyboardButton("Принудительно опубликовать рекламу", callback_data='force_ad_post')
    )
    keyboard.add(InlineKeyboardButton("Назад", callback_data='back_to_main'))
    
    # Статистика
    active_channels = len([c for c in destination_channels if ad_schedule.get(c, {}).get('enabled', False)])
    total_posts = len(ad_posts)
    
    message_text = (
        "📢 Управление рекламными постами\n\n"
        f"📊 Статистика:\n"
        f"• Всего постов в базе: {total_posts}\n"
        f"• Активных каналов с рекламой: {active_channels}\n\n"
        "Выберите действие:"
    )
    
    await bot.edit_message_text(
        message_text,
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        reply_markup=keyboard
    )
    await bot.answer_callback_query(callback_query.id)

# Добавление рекламного поста
@dp.callback_query_handler(lambda c: c.data == 'add_ad_post')
async def add_ad_post_handler(callback_query: types.CallbackQuery, state: FSMContext):
    await AdPostAdding.waiting_for_ad_text.set()
    async with state.proxy() as data:
        data['user_id'] = callback_query.from_user.id
        data['message_id'] = callback_query.message.message_id
    
    await bot.send_message(
        callback_query.from_user.id,
        "📝 Введите текст рекламного поста:\n\n"
        "Вы можете использовать разметку:\n"
        "• **жирный текст**\n"
        "• *курсив*\n"
        "• `моноширинный`\n\n"
        "Для отмены введите /cancel",
        reply_markup=ReplyKeyboardRemove()
    )
    await bot.answer_callback_query(callback_query.id)

@dp.message_handler(state=AdPostAdding.waiting_for_ad_text)
async def process_ad_text(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_ad_creation(message, state)
        return
        
    async with state.proxy() as data:
        data['text'] = message.text
        data['user_id'] = message.from_user.id
    
    await AdPostAdding.waiting_for_ad_image.set()
    await message.reply(
        "🖼 Теперь отправьте изображение для поста (можно пропустить):\n\n"
        "Отправьте изображение как фото или введите 'пропустить' чтобы продолжить без изображения.\n"
        "Для отмены введите /cancel"
    )

@dp.message_handler(state=AdPostAdding.waiting_for_ad_image, content_types=['photo', 'text'])
async def process_ad_image(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_ad_creation(message, state)
        return
    
    async with state.proxy() as data:
        if message.photo:
            # Сохраняем file_id изображения
            data['image'] = message.photo[-1].file_id
        elif message.text and message.text.lower() == 'пропустить':
            data['image'] = None
        else:
            await message.reply("Пожалуйста, отправьте изображение или введите 'пропустить'")
            return
    
    await AdPostAdding.waiting_for_ad_link.set()
    await message.reply(
        "🔗 Теперь введите ссылку для поста (можно пропустить):\n\n"
        "Введите URL или введите 'пропустить' чтобы продолжить без ссылки.\n"
        "Для отмены введите /cancel"
    )

@dp.message_handler(state=AdPostAdding.waiting_for_ad_link)
async def process_ad_link(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_ad_creation(message, state)
        return
    
    async with state.proxy() as data:
        if message.text.lower() == 'пропустить':
            data['link'] = None
        elif message.text.startswith(('http://', 'https://')):
            data['link'] = message.text
        else:
            await message.reply("Пожалуйста, введите корректный URL (начинается с http:// или https://) или 'пропустить'")
            return
    
    # Запрашиваем желаемую дату публикации
    await AdPostAdding.waiting_for_ad_schedule.set()
    await message.reply(
        "📅 Введите желаемую дату и время публикации:\n\n"
        "Формат: ДД.ММ.ГГГГ ЧЧ:ММ\n"
        "Пример: 25.12.2024 14:30\n\n"
        "Или введите 'авто' для автоматического размещения по расписанию.\n"
        "Для отмены введите /cancel"
    )

@dp.message_handler(state=AdPostAdding.waiting_for_ad_schedule)
async def process_ad_schedule(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_ad_creation(message, state)
        return
    
    async with state.proxy() as data:
        if message.text.lower() == 'авто':
            data['schedule_date'] = None
        else:
            try:
                schedule_date = datetime.strptime(message.text, '%d.%m.%Y %H:%M')
                data['schedule_date'] = schedule_date
            except ValueError:
                await message.reply("Неверный формат даты. Используйте формат: ДД.ММ.ГГГГ ЧЧ:ММ\nПример: 25.12.2024 14:30")
                return
    
    # Создаем пост
    post = {
        'id': len(ad_posts) + 1,
        'text': data['text'],
        'image': data.get('image'),
        'link': data.get('link'),
        'schedule_date': data.get('schedule_date'),
        'created_at': datetime.now()
    }
    
    ad_posts.append(post)
    save_ad_posts()
    
    # Формируем финальное сообщение
    post_info = f"📝 Пост #{post['id']}\n"
    post_info += f"Текст: {post['text'][:100]}...\n"
    post_info += f"Изображение: {'✅' if post['image'] else '❌'}\n"
    post_info += f"Ссылка: {post['link'] or '❌'}\n"
    if post['schedule_date']:
        post_info += f"Дата публикации: {post['schedule_date'].strftime('%d.%m.%Y %H:%M')}"
    else:
        post_info += "Дата публикации: Авто (по расписанию)"
    
    await message.reply(f"✅ Рекламный пост добавлен!\n\n{post_info}")
    await state.finish()
    
    # Возвращаемся в меню управления рекламой
    user_id = data['user_id']
    await ad_management_menu_user(user_id)

async def ad_management_menu_user(user_id):
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("Добавить рекламный пост", callback_data='add_ad_post'),
        InlineKeyboardButton("Показать все посты", callback_data='list_ad_posts')
    )
    keyboard.add(
        InlineKeyboardButton("Удалить рекламный пост", callback_data='delete_ad_post'),
        InlineKeyboardButton("Настроить расписание", callback_data='ad_schedule_settings')
    )
    keyboard.add(
        InlineKeyboardButton("Включить/выключить автопостинг", callback_data='toggle_ad_posting'),
        InlineKeyboardButton("Принудительно опубликовать рекламу", callback_data='force_ad_post')
    )
    keyboard.add(InlineKeyboardButton("Назад", callback_data='back_to_main'))
    
    await bot.send_message(user_id, "📢 Управление рекламными постами", reply_markup=keyboard)

async def cancel_ad_creation(message: types.Message, state: FSMContext):
    await state.finish()
    await message.reply("❌ Создание рекламного поста отменено.")
    await ad_management_menu_user(message.from_user.id)

# Список рекламных постов
@dp.callback_query_handler(lambda c: c.data == 'list_ad_posts')
async def list_ad_posts_handler(callback_query: types.CallbackQuery):
    if not ad_posts:
        await bot.answer_callback_query(callback_query.id, "Нет рекламных постов", show_alert=True)
        return
    
    for i, post in enumerate(ad_posts, 1):
        post_info = f"📝 Пост #{post['id']}\n"
        post_info += f"Текст: {post['text'][:200]}...\n"
        post_info += f"Изображение: {'✅' if post['image'] else '❌'}\n"
        post_info += f"Ссылка: {post['link'] or '❌'}\n"
        if post['schedule_date']:
            post_info += f"Дата: {post['schedule_date'].strftime('%d.%m.%Y %H:%M')}\n"
        post_info += f"Создан: {post['created_at'].strftime('%d.%m.%Y %H:%M')}"
        
        keyboard = InlineKeyboardMarkup()
        keyboard.add(InlineKeyboardButton("Удалить", callback_data=f'delete_ad_{post["id"]}'))
        
        await bot.send_message(callback_query.from_user.id, post_info, reply_markup=keyboard)
    
    await bot.answer_callback_query(callback_query.id)

# Удаление рекламного поста
@dp.callback_query_handler(lambda c: c.data.startswith('delete_ad_'))
async def delete_ad_post_handler(callback_query: types.CallbackQuery):
    post_id = int(callback_query.data.split('_')[2])
    
    global ad_posts
    ad_posts = [post for post in ad_posts if post['id'] != post_id]
    save_ad_posts()
    
    await bot.answer_callback_query(callback_query.id, f"Пост #{post_id} удален", show_alert=True)
    await bot.delete_message(callback_query.message.chat.id, callback_query.message.message_id)

# Настройка расписания рекламы
@dp.callback_query_handler(lambda c: c.data == 'ad_schedule_settings')
async def ad_schedule_settings_handler(callback_query: types.CallbackQuery):
    keyboard = InlineKeyboardMarkup(row_width=1)
    
    for channel_id, channel_name in destination_channels.items():
        is_enabled = ad_schedule.get(channel_id, {}).get('enabled', False)
        status = "✅" if is_enabled else "❌"
        keyboard.add(
            InlineKeyboardButton(
                f"{status} {channel_name}",
                callback_data=f'edit_ad_schedule_{channel_id}'
            )
        )
    
    keyboard.add(InlineKeyboardButton("Назад", callback_data='ad_management'))
    
    await bot.edit_message_text(
        "Выберите канал для настройки расписания рекламы:",
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        reply_markup=keyboard
    )
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data.startswith('edit_ad_schedule_'))
async def edit_ad_schedule_handler(callback_query: types.CallbackQuery):
    channel_id = int(callback_query.data.split('_')[3])
    channel_name = destination_channels.get(channel_id, f"Канал {channel_id}")
    
    schedule = ad_schedule.get(channel_id, {'enabled': False, 'interval_hours': 24})
    
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton("Включить/выключить", callback_data=f'toggle_ad_channel_{channel_id}'),
        InlineKeyboardButton("Изменить интервал", callback_data=f'change_ad_interval_{channel_id}')
    )
    keyboard.add(InlineKeyboardButton("Назад", callback_data='ad_schedule_settings'))
    
    status = "✅ Включено" if schedule['enabled'] else "❌ Выключено"
    last_posted = ad_last_posted.get(channel_id)
    last_posted_str = f"\nПоследний пост: {last_posted.strftime('%d.%m.%Y %H:%M')}" if last_posted else "\nПостов еще не было"
    
    message_text = (
        f"Настройки рекламы для: {channel_name}\n\n"
        f"Статус: {status}\n"
        f"Интервал: {schedule['interval_hours']} часов{last_posted_str}"
    )
    
    await bot.edit_message_text(
        message_text,
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        reply_markup=keyboard
    )
    await bot.answer_callback_query(callback_query.id)

@dp.callback_query_handler(lambda c: c.data.startswith('toggle_ad_channel_'))
async def toggle_ad_channel_handler(callback_query: types.CallbackQuery):
    channel_id = int(callback_query.data.split('_')[3])
    
    if channel_id not in ad_schedule:
        ad_schedule[channel_id] = {'enabled': False, 'interval_hours': 24}
    
    ad_schedule[channel_id]['enabled'] = not ad_schedule[channel_id]['enabled']
    save_ad_schedule()
    
    status = "включена" if ad_schedule[channel_id]['enabled'] else "выключена"
    await bot.answer_callback_query(callback_query.id, f"Реклама {status}", show_alert=True)
    
    # Обновляем сообщение
    await edit_ad_schedule_handler(callback_query)

# Принудительная публикация рекламы
@dp.callback_query_handler(lambda c: c.data == 'force_ad_post')
async def force_ad_post_handler(callback_query: types.CallbackQuery):
    if not ad_posts:
        await bot.answer_callback_query(callback_query.id, "Нет рекламных постов для публикации", show_alert=True)
        return
    
    # Выбираем случайный пост
    post = random.choice(ad_posts)
    
    # Публикуем во всех каналах с включенной рекламой
    published_count = 0
    for channel_id in destination_channels:
        if ad_schedule.get(channel_id, {}).get('enabled', False):
            try:
                await publish_ad_post(post, channel_id)
                published_count += 1
            except Exception as e:
                logger.error(f"Ошибка при публикации рекламы в канал {channel_id}: {e}")
    
    await bot.answer_callback_query(
        callback_query.id,
        f"Опубликовано в {published_count} каналах",
        show_alert=True
    )

# Функция публикации рекламного поста
async def publish_ad_post(post, channel_id):
    """Публикует рекламный пост в указанный канал с использованием Telethon"""
    try:
        # Получаем сущность канала
        channel = await client.get_entity(channel_id)
        
        text = post['text']
        if post.get('link'):
            text += f"\n\n🔗 {post['link']}"
        
        if post.get('image'):
            # Если есть изображение, загружаем его и отправляем
            # Для этого нужно скачать изображение по file_id
            try:
                # Получаем информацию о файле
                file_info = await bot.get_file(post['image'])
                file_path = file_info.file_path
                
                # Скачиваем файл
                downloaded_file = await bot.download_file(file_path)
                
                # Сохраняем временно
                temp_filename = f"temp_image_{post['id']}.jpg"
                with open(temp_filename, 'wb') as f:
                    f.write(downloaded_file.read())
                
                # Отправляем через Telethon
                await client.send_file(
                    channel,
                    temp_filename,
                    caption=text,
                    parse_mode='HTML'
                )
                
                # Удаляем временный файл
                os.remove(temp_filename)
            except Exception as e:
                logger.error(f"Ошибка при обработке изображения: {e}")
                # Если не удалось отправить с изображением, отправляем только текст
                await client.send_message(channel, text, parse_mode='HTML')
        else:
            # Если нет изображения, отправляем просто текст
            await client.send_message(channel, text, parse_mode='HTML')
        
        # Обновляем время последнего поста
        ad_last_posted[channel_id] = datetime.now()
        save_ad_last_posted()
        
        logger.info(f"Рекламный пост #{post['id']} опубликован в канал {channel.title}")
        return True
    except Exception as e:
        logger.error(f"Ошибка при публикации рекламного поста в канал {channel_id}: {e}")
        return False

# Функция автоматического постинга рекламы
async def auto_post_advertisements():
    """Автоматическая публикация рекламных постов по расписанию"""
    while True:
        try:
            current_time = datetime.now()
            
            for channel_id, schedule in ad_schedule.items():
                if schedule.get('enabled', False) and ad_posts:
                    last_posted = ad_last_posted.get(channel_id)
                    
                    # Проверяем, нужно ли опубликовать новый пост
                    if (not last_posted or 
                        (current_time - last_posted).total_seconds() >= schedule['interval_hours'] * 3600):
                        
                        # Выбираем случайный пост
                        post = random.choice(ad_posts)
                        await publish_ad_post(post, channel_id)
                        
                        # Ждем 5 секунд между постами в разные каналы
                        await asyncio.sleep(5)
            
            # Проверяем посты с фиксированной датой публикации
            for post in ad_posts:
                if post.get('schedule_date') and post['schedule_date'] <= current_time:
                    # Публикуем пост во все каналы с включенной рекламой
                    for channel_id, schedule in ad_schedule.items():
                        if schedule.get('enabled', False):
                            await publish_ad_post(post, channel_id)
                            await asyncio.sleep(5)
                    
                    # Удаляем дату публикации, чтобы не публиковать повторно
                    post.pop('schedule_date', None)
                    save_ad_posts()
            
        except Exception as e:
            logger.error(f"Ошибка в задаче автопостинга рекламы: {e}")
        
        # Ждем 1 минуту перед следующей проверкой
        await asyncio.sleep(60)

# Запуск задачи автопостинга
async def start_ad_posting_task():
    """Запускает задачу автопостинга рекламы"""
    global ad_posting_task
    if ad_posting_task is None or ad_posting_task.done():
        ad_posting_task = asyncio.create_task(auto_post_advertisements())
        logger.info("Задача автопостинга рекламы запущена")

# Остановка задачи автопостинга
async def stop_ad_posting_task():
    """Останавливает задачу автопостинга рекламы"""
    global ad_posting_task
    if ad_posting_task and not ad_posting_task.done():
        ad_posting_task.cancel()
        try:
            await ad_posting_task
        except asyncio.CancelledError:
            pass
        logger.info("Задача автопостинга рекламы остановлена")

# Включение/выключение автопостинга
@dp.callback_query_handler(lambda c: c.data == 'toggle_ad_posting')
async def toggle_ad_posting_handler(callback_query: types.CallbackQuery):
    global ad_posting_task
    
    if ad_posting_task and not ad_posting_task.done():
        await stop_ad_posting_task()
        status = "выключен"
    else:
        await start_ad_posting_task()
        status = "включен"
    
    await bot.answer_callback_query(
        callback_query.id,
        f"Автопостинг рекламы {status}",
        show_alert=True
    )

# Обработчики отмены для других состояний
@dp.message_handler(commands=['cancel'], state=[ChannelAdding.waiting_for_channel_id,
                                               DestinationChannelAdding.waiting_for_destination_channel_id])
async def cancel_state(message: types.Message, state: FSMContext):
    await state.finish()
    await message.reply("❌ Действие отменено.", reply_markup=ReplyKeyboardRemove())
    await bot.send_message(message.chat.id, "Главное меню:", reply_markup=create_menu_keyboard())

@dp.callback_query_handler(lambda c: c.data == 'show_mapping')
async def process_callback_show_mapping(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)

    try:
        with open('channel_mapping.pickle', 'rb') as f:
            loaded_mapping = pickle.load(f)

        if loaded_mapping:
            mapping_text = "\n".join(f"{channels[source]} ({source}) -> {destination_channels[destination]} ({destination})"
                                     for source, destination in loaded_mapping.items())
            await bot.send_message(callback_query.from_user.id, "Текущие соответствия каналов:\n" + mapping_text)
        else:
            await bot.send_message(callback_query.from_user.id, "Соответствий каналов пока нет.")
    except FileNotFoundError:
        await bot.send_message(callback_query.from_user.id, "Файл соответствий не найден.")
    except Exception as e:
        await bot.send_message(callback_query.from_user.id, f"Произошла ошибка при загрузке соответствий: {e}")

# Обработчик команды /start
@dp.message_handler(commands=['start'])
async def start(message: types.Message):
    if message.from_user.id != my_id and message.from_user.id != bot_id:
        return 

    start_message = "Привет! Я бот для работы с каналами в Telegram.\n\nДля настройки приветствия используйте кнопку 'Настройки приветствия' в меню ниже."
    keyboard = create_menu_keyboard()
    await message.reply(start_message, reply_markup=keyboard)

# Обработчик для кнопки "Модерация"
@dp.callback_query_handler(lambda c: c.data == 'toggle_moderation')
async def toggle_moderation(callback_query: types.CallbackQuery):
    global moderation_active
    moderation_active = not moderation_active

    # Отправляем обновленное меню с актуальным статусом модерации
    keyboard = create_menu_keyboard()
    await bot.edit_message_reply_markup(callback_query.message.chat.id, callback_query.message.message_id, reply_markup=keyboard)

    moderation_text = "Модерация включена" if moderation_active else "Модерация выключена"
    await bot.answer_callback_query(callback_query.id, moderation_text)

@dp.callback_query_handler(lambda c: c.data == 'help')
async def process_callback_help(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    await help(callback_query.message)

@dp.callback_query_handler(lambda c: c.data == 'add_channel')
async def process_callback_add_channel(callback_query: types.CallbackQuery):
    await ChannelAdding.waiting_for_channel_id.set()
    await bot.answer_callback_query(callback_query.id)
    await bot.send_message(callback_query.from_user.id, 
                         'Введите ID канала или его username, который вы хотите добавить:\n\nДля отмены введите /cancel',
                         reply_markup=ReplyKeyboardRemove())
    logger.info("Ожидание ввода ID канала")

@dp.message_handler(state=ChannelAdding.waiting_for_channel_id)
async def add_channel(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_state(message, state)
        return
        
    try:
        channel_input = message.text.strip()
        channel_id = None
        chat = None

        # Проверяем, начинается ли введенное значение с "@" (username)
        if channel_input.startswith("@"):
            username = channel_input[1:]  # Убираем символ "@" в начале
            chat = await client.get_entity(username)
        # Проверяем, начинается ли введенное значение с "-" (ID)
        elif channel_input.startswith("-"):
            channel_id = int(channel_input)
            chat = await client.get_entity(channel_id)

        if chat:
            channels[channel_id or chat.id] = chat.title
            await message.reply(f"✅ Канал {chat.title} (ID: {chat.id}) добавлен", reply_markup=ReplyKeyboardRemove())
            save_channels()
            logger.info(f"Канал {chat.title} добавлен")
        else:
            await message.reply("❌ Канал не найден. Пожалуйста, укажите корректный ID канала или его username (начинается с '@').", 
                              reply_markup=ReplyKeyboardRemove())
            logger.error("Ошибка при добавлении канала")
    except Exception as e:
        await message.reply(f"❌ Произошла ошибка при добавлении канала: {str(e)}", reply_markup=ReplyKeyboardRemove())
        logger.error(f"Ошибка при добавлении канала: {str(e)}")
    finally:
        await state.finish()
        await bot.send_message(message.chat.id, "Главное меню:", reply_markup=create_menu_keyboard())

@dp.callback_query_handler(lambda c: c.data == 'remove_channel')
async def process_callback_remove_channel(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    keyboard = InlineKeyboardMarkup(row_width=1)
    for channel_id, channel_name in channels.items():
        keyboard.insert(InlineKeyboardButton(channel_name, callback_data='remove_channel_' + str(channel_id)))
    keyboard.add(InlineKeyboardButton("Назад", callback_data='back_to_main'))
    await bot.send_message(callback_query.from_user.id, 'Выберите канал, который вы хотите удалить:',
                           reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data and c.data.startswith('remove_channel_'))
async def process_callback_remove_channel_confirm(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    channel_id = int(callback_query.data[len('remove_channel_'):])
    channel_name = channels.pop(channel_id, None)
    if channel_name:
        await bot.send_message(callback_query.from_user.id, f'✅ Канал {channel_name} удален')
        save_channels()
    else:
        await bot.send_message(callback_query.from_user.id, '❌ Канал не найден')
    
    # Возвращаемся к списку каналов
    await process_callback_remove_channel(callback_query)

@dp.callback_query_handler(lambda c: c.data == 'list_channels')
async def process_callback_list_channels(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    await list_channels(callback_query.message)

@dp.callback_query_handler(lambda c: c.data == 'add_destination_channel')
async def process_callback_add_destination_channel(callback_query: types.CallbackQuery):
    await DestinationChannelAdding.waiting_for_destination_channel_id.set()
    await bot.answer_callback_query(callback_query.id)
    await bot.send_message(callback_query.from_user.id, 
                         'Введите ID канала-получателя или его username, который вы хотите добавить:\n\nДля отмены введите /cancel',
                         reply_markup=ReplyKeyboardRemove())

@dp.message_handler(state=DestinationChannelAdding.waiting_for_destination_channel_id)
async def add_destination_channel(message: types.Message, state: FSMContext):
    if message.text == '/cancel':
        await cancel_state(message, state)
        return
        
    try:
        channel_input = message.text.strip()
        channel_id = None
        chat = None

        # Проверяем, начинается ли введенное значение с "@" (username)
        if channel_input.startswith("@"):
            username = channel_input[1:]  # Убираем символ "@" в начале
            chat = await client.get_entity(username)
        # Проверяем, начинается ли введенное значение с "-" (ID)
        elif channel_input.startswith("-"):
            channel_id = int(channel_input)
            chat = await client.get_entity(channel_id)

        if chat:
            destination_channels[channel_id or chat.id] = chat.title
            await message.reply(f"✅ Канал-получатель {chat.title} (ID: {chat.id}) добавлен", reply_markup=ReplyKeyboardRemove())
            save_channels()
            logger.info(f"Канал-получатель {chat.title} добавлен")
        else:
            await message.reply("❌ Канал-получатель не найден. Пожалуйста, укажите корректный ID канала-получателя или его username (начинается с '@').", 
                              reply_markup=ReplyKeyboardRemove())
            logger.error("Ошибка при добавлении канала-получателя")
    except Exception as e:
        await message.reply(f"❌ Произошла ошибка при добавлении канала-получателя: {str(e)}", reply_markup=ReplyKeyboardRemove())
        logger.error(f"Ошибка при добавлении канала-получателя: {str(e)}")
    finally:
        await state.finish()
        await bot.send_message(message.chat.id, "Главное меню:", reply_markup=create_menu_keyboard())

@dp.callback_query_handler(lambda c: c.data == 'remove_destination_channel')
async def process_callback_remove_destination_channel(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    keyboard = InlineKeyboardMarkup(row_width=1)
    for channel_id, channel_name in destination_channels.items():
        keyboard.insert(
            InlineKeyboardButton(channel_name, callback_data='remove_destination_channel_' + str(channel_id)))
    keyboard.add(InlineKeyboardButton("Назад", callback_data='back_to_main'))
    await bot.send_message(callback_query.from_user.id, 'Выберите канал-получатель, который вы хотите удалить:',
                           reply_markup=keyboard)

@dp.callback_query_handler(lambda c: c.data and c.data.startswith('remove_destination_channel_'))
async def process_callback_remove_destination_channel_confirm(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    channel_id = int(callback_query.data[len('remove_destination_channel_'):])
    channel_name = destination_channels.pop(channel_id, None)
    if channel_name:
        await bot.send_message(callback_query.from_user.id, f'✅ Канал-получатель {channel_name} удален')
        save_channels()
    else:
        await bot.send_message(callback_query.from_user.id, '❌ Канал-получатель не найден')
    
    # Возвращаемся к списку каналов-получателей
    await process_callback_remove_destination_channel(callback_query)

@dp.callback_query_handler(lambda c: c.data == 'list_destination_channels')
async def process_callback_list_destination_channels(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    await list_destination_channels(callback_query.message)

@dp.callback_query_handler(lambda c: c.data == 'set_channel_mapping')
async def process_callback_set_channel_mapping(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    await bot.send_message(callback_query.from_user.id,
                           'Пожалуйста, введите ID канала-источника и ID канала-получателя через пробел после команды /set_channel_mapping.')

@dp.callback_query_handler(lambda c: c.data == 'remove_mapping')
async def process_callback_remove_mapping(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)

    global channel_mapping
    channel_mapping.clear()  # Очистка всего словаря соответствий
    save_channels()  # Сохранение изменений

    await bot.send_message(callback_query.from_user.id, '✅ Все соответствия каналов удалены и файл channel_mapping.pickle очищен.')

@dp.callback_query_handler(lambda c: c.data == 'last_messages')
async def process_callback_last_messages(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    await bot.send_message(callback_query.from_user.id,
                           'Пожалуйста, введите количество последних сообщений, которые вы хотите отправить, после команды /last_messages.')

@dp.message_handler(commands=['help'])
async def help(message: types.Message):
    if message.from_user.id != my_id and message.from_user.id != bot_id:
        return  

    help_message = (
        "Список доступных команд:\n"
        "/start - Начало работы с ботом\n"
        "/help - Получить список доступных команд\n"
        "/add_channel - Добавить канал для работы\n"
        "/remove_channel - Удалить канал из списка\n"
        "/list_channels - Показать список добавленных каналов\n"
        "/add_destination_channel - Добавить канал-получатель\n"
        "/remove_destination_channel - Удалить канал-получатель из списка\n"
        "/list_destination_channels - Показать список каналов-получателей\n"
        "/set_channel_mapping - Установить соответствие между каналами\n"
        "/last_messages (ко-во сообщений или all, если все) - Отправить последние сообщения с каналов\n\n"
        "Для настройки приветствия используйте кнопку 'Настройки приветствия' в главном меню.\n"
        "Для управления рекламой используйте кнопку '📢 Управление рекламой' в главном меню."
    )

    await message.reply(help_message)

@dp.message_handler(commands=['add_channel'])
async def add_channel(message: types.Message):
    if message.from_user.id != my_id and message.from_user.id != bot_id:
        return  

    try:
        channel_id = int(message.get_args())
        chat = await client.get_entity(channel_id)
        channels[channel_id] = chat.title
        await message.reply(f"✅ Канал {chat.title} добавлен")
        save_channels()
    except (ValueError, IndexError):
        await message.reply("❌ Пожалуйста, укажите корректный ID канала: /add_channel -1001234567890")

@dp.message_handler(commands=['remove_channel'])
async def remove_channel(message: types.Message):
    if message.from_user.id != my_id and message.from_user.id != bot_id:
        return  

    try:
        channel_id = int(message.get_args())
        if channel_id in channels:
            del channels[channel_id]  # Удаляем, если ключ существует
            await message.reply(f"✅ Канал {channel_id} удален")
            save_channels()
        else:
            await message.reply(f"❌ Канал {channel_id} не найден")
    except (ValueError, IndexError):
        await message.reply("❌ Пожалуйста, укажите корректный ID канала: /remove_channel -1001234567890")

@dp.message_handler(commands=['list_channels'])
async def list_channels(message: types.Message):
    if message.from_user.id != my_id and message.from_user.id != bot_id:
        return  

    if channels:
        await message.reply('\n'.join(f"{name} ({id})" for id, name in channels.items()))
    else:
        await message.reply("❌ Список каналов пуст")

@dp.message_handler(commands=['add_destination_channel'])
async def add_destination_channel(message: types.Message):
    if message.from_user.id != my_id and message.from_user.id != bot_id:
        return 

    try:
        channel_id = int(message.get_args())
        chat = await client.get_entity(channel_id)
        destination_channels[channel_id] = chat.title
        await message.reply(f"✅ Канал-получатель {chat.title} добавлен")
        save_channels()
    except (ValueError, IndexError):
        await message.reply(
            "❌ Пожалуйста, укажите корректный ID канала-получателя: /add_destination_channel -1001234567890")

@dp.message_handler(commands=['remove_destination_channel'])
async def remove_destination_channel(message: types.Message):
    if message.from_user.id != my_id and message.from_user.id != bot_id:
        return 

    try:
        channel_id = int(message.get_args())
        if channel_id in destination_channels:
            del destination_channels[channel_id]  # Удаляем, если ключ существует
            await message.reply(f"✅ Канал-получатель {channel_id} удален")
            save_channels()
        else:
            await message.reply(f"❌ Канал-получатель {channel_id} не найден")
    except (ValueError, IndexError):
        await message.reply(
            "❌ Пожалуйста, укажите корректный ID канала-получателя: /remove_destination_channel -1001234567890")

@dp.message_handler(commands=['list_destination_channels'])
async def list_destination_channels(message: types.Message):
    if message.from_user.id != my_id and message.from_user.id != bot_id:
        return 

    if destination_channels:
        await message.reply('\n'.join(f"{name} ({id})" for id, name in destination_channels.items()))
    else:
        await message.reply("❌ Список каналов-получателей пуст")

@dp.message_handler(commands=['set_channel_mapping'])
async def set_channel_mapping(message: types.Message):
    global channel_mapping

    if message.from_user.id != my_id:
        return  # Игнорировать команду, если ID пользователя не совпадает с my_id

    args = message.get_args().split()
    if len(args) != 2:
        await message.reply(
            "❌ Пожалуйста, укажите ID канала-источника и ID канала-получателя через пробел: /set_channel_mapping -1001234567890 -1000987654321")
        return

    try:
        source_channel_id = int(args[0])
        destination_channel_id = int(args[1])

        if source_channel_id not in channels:
            await message.reply(f"❌ Канал-источник {source_channel_id} не найден в списке источников")
            return

        if destination_channel_id not in destination_channels:
            await message.reply(f"❌ Канал-получатель {destination_channel_id} не найден в списке получателей")
            return

        # Получение объектов каналов и их названий
        source_channel = await client.get_entity(source_channel_id)
        destination_channel = await client.get_entity(destination_channel_id)

        channel_mapping[source_channel_id] = destination_channel_id
        await message.reply(f"✅ Канал {source_channel.title} ({source_channel_id}) теперь будет пересылать контент на канал {destination_channel.title} ({destination_channel_id})")
        save_channels()
        
        # Обновление соответствий в коде
        try:
            with open('channel_mapping.pickle', 'rb') as f:
                channel_mapping = pickle.load(f)
        except FileNotFoundError:
            channel_mapping = {}

    except (ValueError, IndexError):
        await message.reply(
            "❌ Пожалуйста, укажите корректные ID каналов: /set_channel_mapping -1001234567890 -1000987654321")
    except Exception as e:
        await message.reply(f"❌ Произошла ошибка: {e}")

@dp.message_handler(commands=['last_messages'])
async def send_last_messages_handler(message: types.Message):
    if message.from_user.id != my_id and message.from_user.id != bot_id:
        return 

    args = message.get_args().split()
    source_channel_id = None
    limit = 1

    if len(args) == 2:
        try:
            source_channel_id = int(args[0])
            if args[1].lower() == "all":
                limit = None
            else:
                limit = int(args[1])
        except ValueError:
            await message.reply(
                "❌ Пожалуйста, укажите корректные ID исходного канала и количество сообщений: /last_messages -1001234567890 5 или /last_messages -1001234567890 all")
            return
    elif len(args) == 1:
        try:
            if args[0].lower() == "all":
                limit = None
            else:
                limit = int(args[0])
        except ValueError:
            await message.reply(
                "❌ Пожалуйста, укажите корректное количество сообщений: /last_messages 5 или /last_messages all")
            return

    await send_last_messages(source_channel_id, limit)
    if limit is None:
        await message.reply("✅ Все сообщения отправлены!")
    else:
        await message.reply(f"✅ {limit} последних сообщений отправлены!")

async def send_last_messages(source_channel_id=None, limit=None):
    if source_channel_id is not None:
        destination_channel_id = channel_mapping.get(source_channel_id, None)
        if destination_channel_id is None:
            return
        chat = await client.get_entity(source_channel_id)
        messages = await client.get_messages(chat, limit=limit)
    else:
        messages = []
        for source_channel_id, destination_channel_id in channel_mapping.items():
            chat = await client.get_entity(source_channel_id)
            channel_messages = await client.get_messages(chat, limit=limit)
            messages.extend(channel_messages)

    messages = sorted(messages, key=lambda x: x.date)

    grouped_messages = {}
    for message in messages:
        if message.action is None:
            if message.grouped_id:
                if message.grouped_id not in grouped_messages:
                    grouped_messages[message.grouped_id] = [message]
                else:
                    grouped_messages[message.grouped_id].append(message)
            else:
                grouped_messages[message.id] = [message]

    for destination_channel_id in destination_channels:
        for message_group in grouped_messages.values():
            if len(message_group) > 1 and message_group[0].grouped_id:
                media_list = [msg.media for msg in message_group]
                caption = "\n".join([msg.text for msg in message_group if msg.text])
                await client.send_file(destination_channel_id, media_list, caption=caption)
            else:
                for msg in message_group:
                    updated_text = msg.text
                    if msg.media:
                        if isinstance(msg.media, MessageMediaWebPage):
                            # Если есть веб-страница, извлекаем ссылку и отправляем текстовое сообщение
                            webpage_url = msg.media.webpage.url
                            updated_text_with_url = f"{updated_text}\n\n{webpage_url}" if updated_text else webpage_url
                            await client.send_message(destination_channel_id, updated_text_with_url)
                        else:
                            # Отправляем файл на целевой канал
                            await client.send_file(destination_channel_id, msg.media, caption=updated_text)
                    else:
                        # Отправляем текстовое сообщение на целевой канал
                        await client.send_message(destination_channel_id, updated_text)

@dp.callback_query_handler(lambda c: c.data == 'restart_bot')
async def process_restart_bot(callback_query: types.CallbackQuery):
    await bot.answer_callback_query(callback_query.id)
    await restart_bot(callback_query.message)

async def restart_bot(message: types.Message):
    try:
        await message.reply("🔄 Перезагружаю бота... Это может занять несколько секунд.")

        # Остановка бота
        await dp.storage.close()
        await dp.storage.wait_closed()
        
        # Получение и закрытие сессии
        session = await bot.get_session()
        await session.close()

        # Перезапуск скрипта
        os.execl(sys.executable, sys.executable, *sys.argv)

    except Exception as e:
        await message.reply(f"❌ Произошла ошибка при перезагрузке: {e}")

if __name__ == "__main__":
    async def main():
        try:
            # Объявление переменной channel_mapping перед использованием
            global channel_mapping
            channel_mapping = {}

            # Отправка уведомления о запуске бота
            await send_notification("✅ Бот запущен")

            # Обновление соответствий каналов
            try:
                with open('channel_mapping.pickle', 'rb') as f:
                    channel_mapping = pickle.load(f)
            except FileNotFoundError:
                pass

            await client.start()
            await client.connect()

            dp.register_message_handler(start, commands=['start'], commands_prefix='/')
            dp.register_message_handler(help, commands=['help'], commands_prefix='/')

            # Запускаем задачу автопостинга рекламы
            await start_ad_posting_task()

            await dp.start_polling()

        except Exception as e:
            # Отправка уведомления об ошибке
            await send_notification(f"❌ Произошла ошибка: {str(e)}")

        finally:
            # Останавливаем задачу автопостинга
            await stop_ad_posting_task()
            
            # Отправка уведомления об остановке бота
            await send_notification("🛑 Бот остановлен")

            await client.disconnect()

    asyncio.run(main())