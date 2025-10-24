import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, ConversationHandler, MessageHandler, filters
import asyncio
# from dotenv import load_dotenv
import os
import json
from datetime import datetime
import random

# load_dotenv()
TOKEN = os.getenv("TELEGRAM_TOKEN")
WORKOUTS_FILE = "workouts.json"
WEIGHTS_FILE = "weights_data.json"
HISTORY_FILE = "workouts_history.json"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def load_workouts(user_id=None):
    """Carica le schede da file"""
    if os.path.exists(WORKOUTS_FILE):
        try:
            with open(WORKOUTS_FILE, 'r') as f:
                all_workouts = json.load(f)
                if user_id:
                    return all_workouts.get(str(user_id), {})
                return all_workouts
        except:
            return {}
    return {}

def save_workouts(workouts, user_id):
    """Salva le schede su file per utente specifico"""
    all_workouts = load_workouts()
    all_workouts[str(user_id)] = workouts
    with open(WORKOUTS_FILE, 'w') as f:
        json.dump(all_workouts, f, indent=2)

def load_weights_data(user_id=None):
    """Carica i dati dei carichi"""
    if os.path.exists(WEIGHTS_FILE):
        try:
            with open(WEIGHTS_FILE, 'r') as f:
                all_data = json.load(f)
                if user_id:
                    return all_data.get(str(user_id), {})
                return all_data
        except:
            return {}
    return {}

def save_weights_data(data, user_id):
    """Salva i dati dei carichi per utente specifico"""
    all_data = load_weights_data()
    all_data[str(user_id)] = data
    with open(WEIGHTS_FILE, 'w') as f:
        json.dump(all_data, f, indent=2)

def get_last_weight(user_id, exercise_name):
    """Ottiene l'ultimo carico usato per un esercizio"""
    try:
        data = load_weights_data(user_id)
        if not data or 'exercises' not in data:
            return None
        
        if exercise_name not in data['exercises']:
            return None
        
        history = data['exercises'][exercise_name].get('history', [])
        if not history:
            return None
        
        # Gestisci sia formato vecchio (string) che nuovo (dict)
        last_entry = history[-1]
        if isinstance(last_entry, dict):
            return last_entry.get('weight')
        else:
            # Formato vecchio
            return last_entry
    except Exception as e:
        logger.error(f"Errore get_last_weight: {e}")
        return None

def update_weight_for_exercise(user_id, exercise_name, weight):
    """Aggiorna il carico per un esercizio con data"""
    data = load_weights_data(user_id)
    if 'exercises' not in data:
        data['exercises'] = {}
    
    if exercise_name not in data['exercises']:
        data['exercises'][exercise_name] = {'history': [], 'max': None}
    
    # Aggiungi carico con data
    data['exercises'][exercise_name]['history'].append({
        'weight': weight,
        'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    })
    
    # Calcola massimale stimato
    try:
        weight_num = float(weight.replace('kg', '').strip())
        estimated_max = round(weight_num * 1.3, 1)
        data['exercises'][exercise_name]['max'] = estimated_max
    except:
        pass
    
    save_weights_data(data, user_id)

def save_workout_history(user_id, workout_name, exercises_done, weights_used):
    """Salva cronologia allenamento completato con tutti i dettagli"""
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r') as f:
                history = json.load(f)
        except:
            history = {}
    else:
        history = {}
    
    user_id_str = str(user_id)
    if user_id_str not in history:
        history[user_id_str] = []
    
    workout_entry = {
        'date': datetime.now().strftime('%Y-%m-%d'),
        'time': datetime.now().strftime('%H:%M:%S'),
        'datetime': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'workout_name': workout_name,
        'exercises': exercises_done,
        'weights': weights_used,
        'total_exercises': len(exercises_done),
        'completed': True
    }
    
    history[user_id_str].append(workout_entry)
    
    with open(HISTORY_FILE, 'w') as f:
        json.dump(history, f, indent=2)
    
    logger.info(f"Allenamento salvato: {workout_name} per user {user_id}")

# Stati conversazione
MENU = 0
CREATING_WORKOUT = 1
WORKOUT_RUNNING = 2

# Esercizi disponibili
EXERCISES = {
    # Petto
    "bench_press": "Panca Piana",
    "push_ups": "Piegamenti",
    "cable_cross": "Croci ai Cavi",
    # Schiena
    "pull_ups": "Trazioni",
    "lat_machine": "Lat Machine",
    
    # Gambe
    "leg_press": "Leg Press",

    # Spalle
    "military_press": "Military Press",
    "lateral_raise": "Alzate Laterali",
    
    # Core
    "plank": "Plank",

}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Menu principale"""
    welcome_message = """
💪 **Hey Brooo!** 💪

Sei pronto a sollevare un po' di ghisa? 🏋️‍♂️

Scegli un'opzione:
"""
    
    await update.message.reply_text(
        welcome_message,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("➕  Crea Nuova Scheda", callback_data="create")],
            [InlineKeyboardButton("📂  Le Mie Schede", callback_data="load")],
            [InlineKeyboardButton("📊  Storico Allenamenti", callback_data="history")]
        ])
    )
    
    return MENU


#=== Storico Allenamenti ===#
async def show_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mostra storico allenamenti con statistiche"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    
    if not os.path.exists(HISTORY_FILE):
        await query.edit_message_text(
            "📊 **STORICO ALLENAMENTI**\n\nNessun allenamento completato ancora.\n\nInizia ad allenarti per vedere le statistiche!",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("⬅️  Indietro", callback_data="back_menu")
            ]])
        )
        return MENU
    
    try:
        with open(HISTORY_FILE, 'r') as f:
            all_history = json.load(f)
    except:
        all_history = {}
    
    user_history = all_history.get(str(user_id), [])
    
    if not user_history:
        await query.edit_message_text(
            "📊 **STORICO ALLENAMENTI**\n\nNessun allenamento completato ancora.\n\nInizia ad allenarti per vedere le statistiche!",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("⬅️  Indietro", callback_data="back_menu")
            ]])
        )
        return MENU
    
    # Calcola statistiche generali
    total_workouts = len(user_history)
    total_exercises = sum(entry.get('total_exercises', 0) for entry in user_history)
    
    # Conta allenamenti per scheda
    workout_counts = {}
    for entry in user_history:
        name = entry.get('workout_name', 'Sconosciuto')
        workout_counts[name] = workout_counts.get(name, 0) + 1
    
    # Ultimi 5 allenamenti
    recent = user_history[-5:][::-1]  # Ultimi 5, invertiti
    
    message = f"""📊 **STORICO ALLENAMENTI**

━━━━━━━━━━━━━━━━━━

📈 **Statistiche Generali:**
• Allenamenti totali: **{total_workouts}**
• Esercizi completati: **{total_exercises}**

━━━━━━━━━━━━━━━━━━

🏋️ **Schede più usate:**
"""
    
    # Top 3 schede
    sorted_workouts = sorted(workout_counts.items(), key=lambda x: x[1], reverse=True)[:3]
    for name, count in sorted_workouts:
        message += f"• {name}: **{count}x**\n"
    
    message += "\n━━━━━━━━━━━━━━━━━━\n\n"
    message += "🕐 **Ultimi allenamenti:**\n\n"
    
    for entry in recent:
        date = entry.get('date', 'N/A')
        time = entry.get('time', 'N/A')
        name = entry.get('workout_name', 'Sconosciuto')
        exercises = entry.get('total_exercises', 0)
        message += f"📅 {date} - {time}\n"
        message += f"   └ **{name}** ({exercises} esercizi)\n\n"
    
    keyboard = [[
        InlineKeyboardButton("📋  Vedi Dettagli", callback_data="history_details")
    ], [
        InlineKeyboardButton("⬅️  Indietro", callback_data="back_menu")
    ]]
    
    await query.edit_message_text(
        message,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return MENU

async def show_history_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mostra lista dettagliata allenamenti"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    
    try:
        with open(HISTORY_FILE, 'r') as f:
            all_history = json.load(f)
    except:
        all_history = {}
    
    user_history = all_history.get(str(user_id), [])
    
    # Mostra ultimi 10 allenamenti con più dettagli
    recent = user_history[-10:][::-1]
    
    message = "📋 **DETTAGLIO ALLENAMENTI**\n\n"
    
    for i, entry in enumerate(recent, 1):
        date = entry.get('date', 'N/A')
        time = entry.get('time', 'N/A')
        name = entry.get('workout_name', 'Sconosciuto')
        exercises = entry.get('exercises', [])
        weights = entry.get('weights', {})
        
        message += f"**{i}. {date} - {time}**\n"
        message += f"📋 {name}\n"
        message += f"✅ Esercizi: {', '.join(exercises[:3])}"
        if len(exercises) > 3:
            message += f" +{len(exercises)-3}"
        message += "\n"
        
        if weights:
            message += "⚖️ Carichi: "
            weight_list = list(weights.items())[:2]
            for ex, w in weight_list:
                message += f"{ex}: {w}, "
            if len(weights) > 2:
                message += f"+{len(weights)-2}"
            message = message.rstrip(", ")
            message += "\n"
        
        message += "\n"
    
    await query.edit_message_text(
        message,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("⬅️  Indietro", callback_data="history")
        ]])
    )
    return MENU
    """Mostra schede salvate con pulsante elimina"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    workouts = load_workouts(user_id)
    
    if not workouts:
        await query.edit_message_text(
            "Nessuna scheda salvata!",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("⬅️ Indietro", callback_data="back_menu")
            ]])
        )
        return MENU
    
    keyboard = []
    for name in workouts.keys():
        keyboard.append([
            InlineKeyboardButton(f"📋 {name}", callback_data=f"load_{name}"),
            InlineKeyboardButton("🗑️", callback_data=f"delete_{name}")
        ])
    
    keyboard.append([InlineKeyboardButton("⬅️ Indietro", callback_data="back_menu")])
    
    await query.edit_message_text(
        "📂 Schede salvate:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return MENU


#=== Creazione Scheda ===#
async def create_workout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Inizia creazione scheda"""
    query = update.callback_query
    await query.answer()
    
    context.user_data["workout"] = []
    context.user_data["temp_exercise"] = None
    context.user_data["creating_superset"] = False
    context.user_data["temp_superset"] = []
    
    await show_exercise_selection(query, context)
    return CREATING_WORKOUT

async def show_exercise_selection(query, context):
    """Mostra selezione esercizi"""
    if context.user_data.get("workout") or context.user_data.get("creating_superset"):
        # Mostra scheda corrente
        workout_display = "📋 **SCHEDA IN CREAZIONE**\n\n"
        
        # ... (TUTTA LA LOGICA PER VISUALIZZARE LA SCHEDA RIMANE INVARIATA) ...
        # ... (la incollo qui per completezza, ma la modifica è solo in fondo) ...
        
        for i, item in enumerate(context.user_data.get("workout", []), 1):
            if isinstance(item, dict) and item.get("type") == "superset":
                superset_series = item.get("series", 'N/A')
                superset_rest = item.get("rest", 'N/A')
                workout_display += f"**{i}. 🔄 SUPERSET ({superset_series} Serie):**\n"
                for j, ex in enumerate(item.get("exercises", [])):  
                    workout_display += f"    {chr(97+j)}) {ex['name']}\n"
                    workout_display += f"       └ Reps: {ex['reps']}\n"  
                workout_display += f"       **⏱️ Riposo Totale: {superset_rest}s**\n"  
                workout_display += "\n"
            else:
                workout_display += f"**{i}.** {item['name']}\n"
                workout_display += f"     ├ Serie: {item['series']}\n"
                workout_display += f"     ├ Reps: {item['reps']}\n"
                workout_display += f"     └ Riposo: {item['rest']}s\n\n"
        
        if context.user_data.get("creating_superset"):
            temp_superset = context.user_data.get("temp_superset", [])
            if temp_superset:
                workout_display += "🔄 **SUPERSET IN CREAZIONE:**\n"
                for j, ex in enumerate(temp_superset):
                    workout_display += f"    {chr(97+j)}) {ex['name']} - {ex['series']}x{ex['reps']}\n"
                workout_display += "\n"
        
        workout_display += "Aggiungi altri esercizi o procedi:"
        
        keyboard = []
        exercises_list = list(EXERCISES.items())
        for i in range(0, len(exercises_list), 2):
            row = []
            for j in range(2):
                if i + j < len(exercises_list):
                    key, name = exercises_list[i + j]
                    row.append(InlineKeyboardButton(name, callback_data=f"add_{key}"))
            keyboard.append(row)
        
        keyboard.append([InlineKeyboardButton("✏️  Esercizio Personalizzato", callback_data="add_custom_exercise")])
        
        if context.user_data.get("creating_superset"):
            temp_superset = context.user_data.get("temp_superset", [])
            if len(temp_superset) >= 2:
                keyboard.append([InlineKeyboardButton("✅  Completa Superset", callback_data="complete_superset")])
            keyboard.append([InlineKeyboardButton("❌  Annulla Superset", callback_data="cancel_superset")])
        else:
            keyboard.append([InlineKeyboardButton("🔄  Crea Superset", callback_data="start_superset")])
        
        if not context.user_data.get("creating_superset"):
            workout_items = context.user_data.get("workout", [])
            if workout_items:
                
                # === MODIFICA QUI ===
                # Aggiungi il pulsante Riordina se ci sono almeno 2 esercizi
                if len(workout_items) >= 2:
                    keyboard.append([InlineKeyboardButton("🔄  Riordina Esercizi", callback_data="reorder_start")])
                # ==================
                
                keyboard.append([InlineKeyboardButton("🗑️ Elimina Esercizio", callback_data="delete_exercise_flow")])
                keyboard.append([InlineKeyboardButton("✅  Avvia Allenamento", callback_data="start_training")])
                keyboard.append([InlineKeyboardButton("💾  Salva Scheda", callback_data="save_workout")])
            
        await query.edit_message_text(
            workout_display,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    else:
        # ... (QUESTO BLOCCO 'ELSE' RIMANE INVARIATO) ...
        keyboard = []
        exercises_list = list(EXERCISES.items())
        for i in range(0, len(exercises_list), 2):
            row = []
            for j in range(2):
                if i + j < len(exercises_list):
                    key, name = exercises_list[i + j]
                    row.append(InlineKeyboardButton(name, callback_data=f"add_{key}"))
            keyboard.append(row)
        
        keyboard.append([InlineKeyboardButton("✏️  Esercizio Personalizzato", callback_data="add_custom_exercise")])
        keyboard.append([InlineKeyboardButton("🔄  Crea Superset", callback_data="start_superset")])
        keyboard.append([InlineKeyboardButton("⬅️  Indietro", callback_data="back_menu")])
        
        await query.edit_message_text(
            "🏋️ **SELEZIONA ESERCIZIO**\n\nScegli un esercizio dalla lista:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

async def select_exercise(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Seleziona esercizio"""
    query = update.callback_query
    await query.answer()
    
    exercise_key = query.data.split("_", 1)[1]
    exercise_name = EXERCISES[exercise_key]
    
    # Se stiamo creando superset, chiedi solo ripetizioni
    if context.user_data.get("creating_superset"):
        context.user_data["temp_exercise"] = {
            "key": exercise_key,
            "name": exercise_name
        }
        
        keyboard = [
            [InlineKeyboardButton("5", callback_data="reps_5"),
             InlineKeyboardButton("8", callback_data="reps_8"),
             InlineKeyboardButton("10", callback_data="reps_10"),
             InlineKeyboardButton("12", callback_data="reps_12"),
             InlineKeyboardButton("15", callback_data="reps_15")],
            [InlineKeyboardButton("✏️  Numero Personalizzato", callback_data="reps_custom")]
        ]
        
        await query.edit_message_text(
            f"💪 **{exercise_name}**\n\nQuante ripetizioni?",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    else:
        # Flusso normale
        context.user_data["temp_exercise"] = {
            "key": exercise_key,
            "name": exercise_name
        }
        
        keyboard = [
            [InlineKeyboardButton("1", callback_data="series_1"), 
             InlineKeyboardButton("2", callback_data="series_2"),
             InlineKeyboardButton("3", callback_data="series_3"),
             InlineKeyboardButton("4", callback_data="series_4"),
             InlineKeyboardButton("5", callback_data="series_5")],
            [InlineKeyboardButton("✏️  Numero Personalizzato", callback_data="series_custom")]
        ]
        
        await query.edit_message_text(
            f"💪 **{exercise_name}**\n\n🔢 Quante serie vuoi fare?",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    return CREATING_WORKOUT

async def add_custom_exercise(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Chiedi nome esercizio personalizzato"""
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        "✏️ Inserisci il nome dell'esercizio personalizzato:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("❌ Annulla", callback_data="back_to_exercise_selection")
        ]])
    )
    
    context.user_data["awaiting_custom_exercise_name"] = True
    return CREATING_WORKOUT

async def select_series(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Seleziona numero serie"""
    query = update.callback_query
    await query.answer()
    
    if query.data == "series_custom":
        await query.edit_message_text(
            "✏️ **SERIE PERSONALIZZATE**\n\nInserisci il numero di serie:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("❌  Annulla", callback_data="back_to_exercise_selection")
            ]])
        )
        context.user_data["awaiting_custom_series"] = True
        return CREATING_WORKOUT
    
    series = int(query.data.split("_")[1])
    context.user_data["temp_exercise"]["series"] = series
    
    keyboard = [
        [InlineKeyboardButton("5", callback_data="reps_5"),
         InlineKeyboardButton("8", callback_data="reps_8"),
         InlineKeyboardButton("10", callback_data="reps_10"),
         InlineKeyboardButton("12", callback_data="reps_12"),
         InlineKeyboardButton("15", callback_data="reps_15")],
        [InlineKeyboardButton("✏️  Numero Personalizzato", callback_data="reps_custom")]
    ]
    
    await query.edit_message_text(
        f"✅ Serie: **{series}**\n\n🔄 Quante ripetizioni per serie?",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def select_reps(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Seleziona ripetizioni"""
    query = update.callback_query
    await query.answer()
    
    if query.data == "reps_custom":
        await query.edit_message_text(
            "✏️ **RIPETIZIONI PERSONALIZZATE**\n\nInserisci il numero di ripetizioni:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("❌  Annulla", callback_data="back_to_exercise_selection")
            ]])
        )
        context.user_data["awaiting_custom_reps"] = True
        return CREATING_WORKOUT
    
    reps = int(query.data.split("_")[1])
    context.user_data["temp_exercise"]["reps"] = reps
    
    # Se stiamo creando superset, aggiungi direttamente
    if context.user_data.get("creating_superset"):
        # Assegna serie e riposo presi all'inizio del flow Superset
        context.user_data["temp_exercise"]["series"] = context.user_data.get("superset_series", 3)
        context.user_data["temp_exercise"]["rest"] = 0 
        context.user_data.setdefault("temp_superset", []).append(context.user_data["temp_exercise"])
        context.user_data["temp_exercise"] = None
        
        await show_exercise_selection(query, context)
    else:
        # Flusso normale - chiedi riposo
        keyboard = [
            [InlineKeyboardButton("30s", callback_data="rest_30"),
             InlineKeyboardButton("60s", callback_data="rest_60"),
             InlineKeyboardButton("90s", callback_data="rest_90"),
             InlineKeyboardButton("2min", callback_data="rest_120"),
             InlineKeyboardButton("3min", callback_data="rest_180")],
            [InlineKeyboardButton("✏️  Tempo Personalizzato", callback_data="rest_custom")]
        ]
        
        await query.edit_message_text(
            f"✅ Ripetizioni: **{reps}**\n\n⏱️ Quanto tempo di riposo tra le serie?",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

async def select_rest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Seleziona tempo riposo e aggiungi esercizio (SOLO PER ESERCIZI SINGOLI)"""
    query = update.callback_query
    await query.answer()
    
    if query.data == "rest_custom":
        await query.edit_message_text(
            "✏️ Inserisci i secondi di riposo:",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("❌ Annulla", callback_data="back_to_exercise_selection")
            ]])
        )
        context.user_data["awaiting_custom_rest"] = True
        return CREATING_WORKOUT
    
    rest = int(query.data.split("_")[1])
    context.user_data["temp_exercise"]["rest"] = rest
    
    # Aggiungi l'esercizio normalmente (flusso singolo)
    context.user_data["workout"].append(context.user_data["temp_exercise"])
    context.user_data["temp_exercise"] = None
    await show_exercise_selection(query, context)
    return CREATING_WORKOUT # Aggiunto return per coerenza

async def start_superset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Inizia creazione superset - chiedi serie comuni"""
    query = update.callback_query
    await query.answer()
    
    context.user_data["creating_superset"] = True
    context.user_data["temp_superset"] = []
    
    keyboard = [
        [InlineKeyboardButton("1", callback_data="superset_series_1"), 
         InlineKeyboardButton("2", callback_data="superset_series_2"),
         InlineKeyboardButton("3", callback_data="superset_series_3"),
         InlineKeyboardButton("4", callback_data="superset_series_4"),
         InlineKeyboardButton("5", callback_data="superset_series_5")],
        [InlineKeyboardButton("❌  Annulla", callback_data="cancel_superset")]
    ]
    
    await query.edit_message_text(
        "🔄 **CREA SUPERSET**\n\nQuante serie vuoi fare per tutto il superset?",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def set_superset_series(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Imposta serie per superset"""
    query = update.callback_query
    await query.answer()
    
    series = int(query.data.split("_")[2])
    context.user_data["superset_series"] = series
    
    keyboard = [
        [InlineKeyboardButton("30s", callback_data="superset_rest_30"),
         InlineKeyboardButton("60s", callback_data="superset_rest_60"),
         InlineKeyboardButton("90s", callback_data="superset_rest_90"),
         InlineKeyboardButton("2min", callback_data="superset_rest_120"),
         InlineKeyboardButton("3min", callback_data="superset_rest_180")],
        [InlineKeyboardButton("❌  Annulla", callback_data="cancel_superset")]
    ]
    
    await query.edit_message_text(
        f"✅ Serie: **{series}**\n\n⏱️ Quanto riposo tra i superset?",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def set_superset_rest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Imposta riposo e inizia selezione esercizi"""
    query = update.callback_query
    await query.answer()
    
    rest = int(query.data.split("_")[2])
    context.user_data["superset_rest"] = rest
    
    await query.edit_message_text(
        f"✅ Serie: **{context.user_data['superset_series']}**\n"
        f"✅ Riposo: **{rest}s**\n\n"
        "Ora seleziona gli esercizi del superset (minimo 2):",
        parse_mode="Markdown"
    )
    
    await show_exercise_selection(query, context)

async def complete_superset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Completa e salva il superset"""
    query = update.callback_query
    await query.answer()
    
    temp_superset = context.user_data.get("temp_superset", [])
    
    if len(temp_superset) < 2:
        await query.answer("⚠️ Servono almeno 2 esercizi per un superset!", show_alert=True)
        return CREATING_WORKOUT
    
    # *** NUOVO FORMATO: Dizionario con metadati ***
    superset_data = {
        "type": "superset",
        "exercises": temp_superset,
        "series": context.user_data.get("superset_series"),
        "rest": context.user_data.get("superset_rest")
    }
    
    context.user_data["workout"].append(superset_data)
    
    # Pulisci i dati temporanei del superset
    context.user_data["creating_superset"] = False
    context.user_data["temp_superset"] = []
    context.user_data.pop("superset_series", None)
    context.user_data.pop("superset_rest", None) 
    
    await query.answer("✅ Superset aggiunto!", show_alert=True)
    await show_exercise_selection(query, context)
    return CREATING_WORKOUT

async def cancel_superset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Annulla creazione superset"""
    query = update.callback_query
    await query.answer()
    
    context.user_data["creating_superset"] = False
    context.user_data["temp_superset"] = []
    
    await query.answer("❌ Superset annullato", show_alert=True)
    await show_exercise_selection(query, context)

async def continue_to_reps(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Continua alla selezione ripetizioni"""
    query = update.callback_query
    await query.answer()
    
    series = context.user_data["temp_exercise"]["series"]
    
    keyboard = [
        [InlineKeyboardButton("5", callback_data="reps_5"),
         InlineKeyboardButton("8", callback_data="reps_8"),
         InlineKeyboardButton("10", callback_data="reps_10"),
         InlineKeyboardButton("12", callback_data="reps_12"),
         InlineKeyboardButton("15", callback_data="reps_15")],
        [InlineKeyboardButton("✏️ Personalizzato", callback_data="reps_custom")]
    ]
    
    await query.edit_message_text(
        f"Serie: {series}\nQuante ripetizioni?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def continue_to_rest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Continua alla selezione riposo"""
    query = update.callback_query
    await query.answer()
    
    reps = context.user_data["temp_exercise"]["reps"]
    
    keyboard = [
        [InlineKeyboardButton("30s", callback_data="rest_30"),
         InlineKeyboardButton("60s", callback_data="rest_60"),
         InlineKeyboardButton("90s", callback_data="rest_90"),
         InlineKeyboardButton("120s", callback_data="rest_120"),
         InlineKeyboardButton("180s", callback_data="rest_180")],
        [InlineKeyboardButton("✏️ Personalizzato", callback_data="rest_custom")]
    ]
    
    await query.edit_message_text(
        f"Ripetizioni: {reps}\nTempo di riposo?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def continue_add_exercises(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Continua ad aggiungere esercizi"""
    query = update.callback_query
    await query.answer()
    
    await show_exercise_selection(query, context)

async def back_to_exercise_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Torna alla selezione esercizi annullando input personalizzato"""
    query = update.callback_query
    await query.answer()
    
    context.user_data["awaiting_custom_series"] = False
    context.user_data["awaiting_custom_reps"] = False
    context.user_data["awaiting_custom_rest"] = False
    context.user_data["awaiting_custom_exercise_name"] = False
    
    await show_exercise_selection(query, context)

async def delete_exercise_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Mostra all'utente la lista degli esercizi attuali per selezionare quello da eliminare.
    """
    query = update.callback_query
    await query.answer()

    workout = context.user_data.get("workout", [])

    if not workout:
        text = "La scheda di allenamento è attualmente vuota. Non c'è nulla da eliminare."
        await query.edit_message_text(text)
        # Ritorna alla selezione normale degli esercizi
        await show_exercise_selection(query, context)
        return CREATING_WORKOUT

    # Costruisci la tastiera inline con gli esercizi
    keyboard = []
    for i, item in enumerate(workout):
        # Assegna 'del_ex_i' come callback_data per l'handler successivo
        if isinstance(item, list):
            superset_name = f"SS {i+1}: " + " + ".join([ex.get('name', 'N/D') for ex in item])
            keyboard.append([InlineKeyboardButton(superset_name, callback_data=f"del_ex_{i}")])
        else:
            exercise_name = item.get('name', 'N/D')
            keyboard.append([InlineKeyboardButton(f"Esercizio {i+1}: {exercise_name}", callback_data=f"del_ex_{i}")])

    # Aggiunge un pulsante per annullare e tornare al menu principale di CREATING_WORKOUT
    keyboard.append([InlineKeyboardButton("❌ Annulla", callback_data="cancel_delete")])

    reply_markup = InlineKeyboardMarkup(keyboard)
    text = "Seleziona l'esercizio (o superset) che vuoi **eliminare** dalla scheda:"

    await query.edit_message_text(text, reply_markup=reply_markup)
        
    return CREATING_WORKOUT # Rimanere nello stato di creazione

async def delete_exercise(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Rimuove l'esercizio selezionato e torna al menu di creazione scheda.
    """
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data == "cancel_delete":
        # L'utente ha annullato l'operazione
        await query.edit_message_text("Eliminazione annullata.")
    
    else:
        # Estrae l'indice dalla callback_data (es. 'del_ex_2')
        try:
            index_to_delete = int(data.split('_')[-1])
        except ValueError:
            await query.edit_message_text("Errore. Riprova.")
            await show_exercise_selection(query, context)
            return CREATING_WORKOUT
            
        workout = context.user_data.get("workout", [])
        
        if 0 <= index_to_delete < len(workout):
            deleted_item = workout.pop(index_to_delete)
            context.user_data["workout"] = workout
            
            # Prepara il nome per la conferma
            if isinstance(deleted_item, list):
                item_name = "Superset: " + " + ".join([ex.get('name', 'N/D') for ex in deleted_item])
            else:
                item_name = deleted_item.get('name', 'N/D')
                
            await query.edit_message_text(f"✅ L'elemento **{item_name}** è stato rimosso dalla scheda.")
        else:
            await query.edit_message_text("L'indice selezionato non è valido.")

    # In ogni caso, dopo l'operazione torna alla visualizzazione principale della creazione scheda
    # (dando all'utente la possibilità di aggiungere o eliminare altro)
    await show_exercise_selection(query, context)
    return CREATING_WORKOUT

def _get_item_name(item):
    """Funzione helper per ottenere il nome di un esercizio o superset"""
    if isinstance(item, dict) and item.get("type") == "superset":
        exercises = item.get("exercises", [])
        return "🔄 SUPERSET: " + " + ".join([ex.get('name', 'N/D') for ex in exercises])
    else:
        return item.get('name', 'N/D')

async def reorder_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Fase 1: Mostra la lista degli esercizi da spostare"""
    query = update.callback_query
    await query.answer()

    workout = context.user_data.get("workout", [])
    keyboard = []

    for i, item in enumerate(workout):
        item_name = _get_item_name(item)
        # Mostra l'indice attuale (1-based) e il nome
        keyboard.append([
            InlineKeyboardButton(f"{i+1}. {item_name}", callback_data=f"reorder_source_{i}")
        ])

    keyboard.append([InlineKeyboardButton("❌ Annulla Riordino", callback_data="reorder_cancel")])

    await query.edit_message_text(
        "🔄 **RIORDINA ESERCIZI**\n\n1. Seleziona l'esercizio che vuoi **spostare**:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return CREATING_WORKOUT

async def reorder_select_source(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Fase 2: Memorizza la sorgente e chiede la destinazione (con filtro)"""
    query = update.callback_query
    await query.answer()
    
    source_index = int(query.data.split("_")[-1])
    context.user_data["reorder_source_index"] = source_index

    workout = context.user_data.get("workout", [])
    item_name = _get_item_name(workout[source_index])
    
    keyboard = []
    for i, item in enumerate(workout):
        # === FIX: Non mostrare l'esercizio stesso come destinazione ===
        if i == source_index:
            continue
        # =============================================================

        # Mostra le possibili posizioni di destinazione
        keyboard.append([
            InlineKeyboardButton(f"📍 Sposta prima di '{_get_item_name(item)}' (Pos. {i+1})", callback_data=f"reorder_dest_{i}")
        ])
    
    # Opzione per spostare alla fine
    keyboard.append([
        InlineKeyboardButton(f"📍 Sposta in fondo (Pos. {len(workout)+1})", callback_data=f"reorder_dest_{len(workout)}")
    ])
    
    keyboard.append([InlineKeyboardButton("❌ Annulla Riordino", callback_data="reorder_cancel")])

    await query.edit_message_text(
        f"2. Seleziona la **nuova posizione** per:\n*'{item_name}'*",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return CREATING_WORKOUT

async def reorder_select_destination(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Fase 3: Esegue lo spostamento e torna all'editor"""
    query = update.callback_query
    await query.answer()

    dest_index = int(query.data.split("_")[-1])
    source_index = context.user_data.pop("reorder_source_index", None)

    if source_index is None:
        await query.answer("Si è verificato un errore. Riprova.", show_alert=True)
        return await show_exercise_selection(query, context)

    workout = context.user_data.get("workout", [])
    
    # Esegui lo spostamento:
    # 1. Rimuovi l'elemento dalla posizione originale
    item_to_move = workout.pop(source_index)
    
    # 2. Inseriscilo nella nuova posizione
    #    (Se l'indice di destinazione è uguale alla lunghezza, 'insert' lo aggiunge in coda)
    workout.insert(dest_index, item_to_move)

    context.user_data["workout"] = workout
    await query.answer("✅ Ordine aggiornato!", show_alert=True)

    # Torna alla schermata principale di creazione
    return await show_exercise_selection(query, context)

async def reorder_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Annulla l'operazione di riordino"""
    query = update.callback_query
    await query.answer()
    
    # Pulisce i dati temporanei
    context.user_data.pop("reorder_source_index", None)
    
    await query.edit_message_text("Riordino annullato.")
    
    # Torna alla schermata principale di creazione
    return await show_exercise_selection(query, context)


#=== Salvataggio Scheda ===#
async def save_workout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Chiedi nome scheda o salva se in modifica"""
    query = update.callback_query
    await query.answer()
    
    # Se stiamo modificando una scheda esistente
    if context.user_data.get("editing_existing"):
        workout_name = context.user_data.get("workout_name", "Allenamento")
        user_id = query.from_user.id
        
        workouts = load_workouts(user_id)
        workouts[workout_name] = context.user_data["workout"]
        save_workouts(workouts, user_id)
        
        context.user_data["editing_existing"] = False
        
        await query.edit_message_text(
            f"✅ Scheda '{workout_name}' aggiornata!",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 Menu", callback_data="back_menu")
            ]])
        )
    else:
        # Nuova scheda - chiedi nome
        await query.edit_message_text(
            "💾 Inserisci un nome per la scheda:",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("❌ Annulla", callback_data="back_menu")
            ]])
        )
        
        context.user_data["awaiting_workout_name"] = True

async def handle_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Gestisce input testo per nome scheda, carico, valori personalizzati e nome esercizio"""
    # Gestione nome scheda
    if context.user_data.get("awaiting_workout_name"):
        workout_name = update.message.text.strip()
        user_id = update.message.from_user.id
        
        workouts = load_workouts(user_id)
        workouts[workout_name] = context.user_data["workout"]
        save_workouts(workouts, user_id)
        
        context.user_data["awaiting_workout_name"] = False
        
        await update.message.reply_text(
            f"✅ Scheda '{workout_name}' salvata!",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 Menu", callback_data="back_menu")
            ]])
        )
    
    # Gestione nome esercizio personalizzato
    elif context.user_data.get("awaiting_custom_exercise_name"):
        exercise_name = update.message.text.strip()
        
        if not exercise_name:
            await update.message.reply_text("⚠️ Il nome non può essere vuoto!")
            return
        
        context.user_data["temp_exercise"] = {
            "key": "custom",
            "name": exercise_name
        }
        context.user_data["awaiting_custom_exercise_name"] = False
        
        keyboard = [
            [InlineKeyboardButton("1", callback_data="series_1"), 
             InlineKeyboardButton("2", callback_data="series_2"),
             InlineKeyboardButton("3", callback_data="series_3"),
             InlineKeyboardButton("4", callback_data="series_4"),
             InlineKeyboardButton("5", callback_data="series_5")],
            [InlineKeyboardButton("✏️ Personalizzato", callback_data="series_custom")]
        ]
        
        await update.message.reply_text(
            f"✅ Esercizio: {exercise_name}\n\nQuante serie?",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    # Gestione carico
    elif context.user_data.get("awaiting_weight"):
        weight_input = update.message.text.strip()
        user_id = update.message.from_user.id
        exercise_name = context.user_data.get("weight_exercise")
        
        # Normalizza input (aggiungi kg se mancante)
        if not weight_input.endswith('kg'):
            weight_input = f"{weight_input}kg"
        
        # Salva in session e in weights_data
        context.user_data.setdefault("session_weights", {})[exercise_name] = weight_input
        update_weight_for_exercise(user_id, exercise_name, weight_input)
        
        context.user_data["awaiting_weight"] = False
        
        await update.message.reply_text(
            f"✅ Carico impostato: {weight_input}",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("⬅️ Torna all'esercizio", callback_data="back_to_exercise")
            ]])
        )
    
    # Gestione serie personalizzate
    elif context.user_data.get("awaiting_custom_series"):
        try:
            series = int(update.message.text.strip())
            context.user_data["temp_exercise"]["series"] = series
            context.user_data["awaiting_custom_series"] = False
            
            await update.message.reply_text(
                f"✅ Serie impostate: {series}",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("➡️ Continua", callback_data="continue_to_reps")
                ]])
            )
        except ValueError:
            await update.message.reply_text("⚠️ Inserisci un numero valido!")
    
    # Gestione ripetizioni personalizzate
    elif context.user_data.get("awaiting_custom_reps"):
        try:
            reps = int(update.message.text.strip())
            context.user_data["temp_exercise"]["reps"] = reps
            context.user_data["awaiting_custom_reps"] = False
            
            await update.message.reply_text(
                f"✅ Ripetizioni impostate: {reps}",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("➡️ Continua", callback_data="continue_to_rest")
                ]])
            )
        except ValueError:
            await update.message.reply_text("⚠️ Inserisci un numero valido!")
    
    # Gestione riposo personalizzato
    elif context.user_data.get("awaiting_custom_rest"):
        try:
            rest = int(update.message.text.strip())
            context.user_data["temp_exercise"]["rest"] = rest
            context.user_data["awaiting_custom_rest"] = False
            
            # Aggiungi esercizio
            context.user_data["workout"].append(context.user_data["temp_exercise"])
            context.user_data["temp_exercise"] = None
            
            await update.message.reply_text(
                f"✅ Riposo impostato: {rest}s\n\nEsercizio aggiunto!",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("➡️ Continua", callback_data="continue_add_exercises")
                ]])
            )
        except ValueError:
            await update.message.reply_text("⚠️ Inserisci un numero valido!")


#=== Caricamento Schede, Modifica ed Eliminazione Scheda ===#
async def load_workout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mostra schede salvate (layout 50/50)"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    workouts = load_workouts(user_id)
    
    if not workouts:
        await query.edit_message_text(
            "Nessuna scheda salvata!",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("⬅️ Indietro", callback_data="back_menu")
            ]])
        )
        return MENU
    
    keyboard = []
    for name in workouts.keys():
        # Riga 50/50
        keyboard.append([
            # Pulsante 1: Carica la scheda
            InlineKeyboardButton(f"📋 {name}", callback_data=f"load_{name}"),
            # Pulsante 2: Apre le azioni
            InlineKeyboardButton("⚙️ Azioni", callback_data=f"actions_{name}")
        ])
    
    keyboard.append([InlineKeyboardButton("⬅️ Indietro", callback_data="back_menu")])
    
    await query.edit_message_text(
        "📂 Schede salvate:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return MENU

async def show_workout_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mostra i pulsanti Modifica ed Elimina per una scheda"""
    query = update.callback_query
    await query.answer()
    
    # Estrae il nome da "actions_{name}"
    workout_name = query.data.split("_", 1)[1]
    
    keyboard = [
        [
            InlineKeyboardButton("✏️ Modifica", callback_data=f"edit_{workout_name}"),
            InlineKeyboardButton("🗑️ Elimina", callback_data=f"delete_{workout_name}")
        ],
        [
            InlineKeyboardButton("⬅️ Torna alle schede", callback_data="load")
        ]
    ]
    
    await query.edit_message_text(
        f"Seleziona un'azione per:\n**{workout_name}**",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return MENU

async def delete_workout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Conferma eliminazione scheda"""
    query = update.callback_query
    await query.answer()
    
    workout_name = query.data.split("_", 1)[1]
    
    keyboard = [[
        # Testo aggiornato per coerenza
        InlineKeyboardButton("✅ Sì, elimina", callback_data=f"confirm_delete_{workout_name}"),
        InlineKeyboardButton("❌ Annulla", callback_data="load")
    ]]
    
    await query.edit_message_text(
        f"⚠️ Eliminare '{workout_name}'?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def confirm_delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Elimina scheda"""
    query = update.callback_query
    await query.answer()
    
    workout_name = query.data.split("_", 2)[2]
    user_id = query.from_user.id
    
    workouts = load_workouts(user_id)
    if workout_name in workouts:
        del workouts[workout_name]
        save_workouts(workouts, user_id)
    
    await query.answer("🗑️ Scheda eliminata!", show_alert=True)
    await load_workout(update, context)

async def edit_workout_load(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Carica scheda per modifica"""
    query = update.callback_query
    await query.answer()
    
    workout_name = query.data.split("_", 1)[1]
    user_id = query.from_user.id
    
    workouts = load_workouts(user_id)
    workout = workouts.get(workout_name, [])
    
    if not workout:
        await query.edit_message_text(
            "⚠️ Scheda non trovata!",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("⬅️ Indietro", callback_data="load")
            ]])
        )
        return MENU
    
    # Carica scheda in modifica
    context.user_data["workout"] = workout
    context.user_data["workout_name"] = workout_name
    context.user_data["editing_existing"] = True
    context.user_data["temp_exercise"] = None
    context.user_data["creating_superset"] = False
    context.user_data["temp_superset"] = []
    
    await show_exercise_selection(query, context)
    return CREATING_WORKOUT


# === Caricamento Scheda Selezionata per allenamento === #

async def load_selected_workout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Carica scheda selezionata e mostra anteprima"""
    query = update.callback_query
    await query.answer()
    
    workout_name = query.data.split("_", 1)[1]
    user_id = query.from_user.id
    
    workouts = load_workouts(user_id)
    workout = workouts.get(workout_name, [])
    
    if not workout:
        await query.edit_message_text(
            "⚠️ Scheda non trovata!",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("⬅️ Indietro", callback_data="load")
            ]])
        )
        return MENU
    
    # Salva temporaneamente
    context.user_data["temp_workout"] = workout
    context.user_data["temp_workout_name"] = workout_name
    
    # Mostra anteprima
    preview = f"📋 **{workout_name}**\n\n"
    total_exercises = 0
    total_series = 0
    
    for i, item in enumerate(workout, 1):
        # *** MODIFICA: Gestione nuovo formato Superset (Dizionario) ***
        if isinstance(item, dict) and item.get("type") == "superset":
            exercises = item.get('exercises', [])
            series = item.get('series', 'N/A')
            rest = item.get('rest', 'N/A')
            
            preview += f"{i}. **🔄 SUPERSET** ({series} serie)\n"
            for j, ex in enumerate(exercises):
                preview += f"   {chr(97+j)}) {ex['name']} - {ex['reps']} reps\n"
            preview += f"   └ Riposo: {rest}s\n\n"
            
            total_exercises += len(exercises)
            total_series += series
        # *** GESTIONE ESERCIZIO NORMALE ***
        else:
            # Assumendo item è il dizionario dell'esercizio singolo
            preview += f"{i}. {item['name']}\n"
            preview += f"   └ {item['series']} serie x {item['reps']} reps ({item['rest']}s riposo)\n\n"
            total_exercises += 1
            total_series += item['series']
    
    preview += f"📊 Totale: {total_exercises} esercizi, {total_series} serie"
    
    keyboard = [[
        InlineKeyboardButton("✅ Inizia allenamento", callback_data="confirm_start_workout")
    ], [
        InlineKeyboardButton("⬅️ Indietro", callback_data="load")
    ]]
    
    await query.edit_message_text(
        preview,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return MENU

async def confirm_start_workout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Conferma e inizia allenamento"""
    query = update.callback_query
    await query.answer()
    
    context.user_data["workout"] = context.user_data.pop("temp_workout", [])
    context.user_data["workout_name"] = context.user_data.pop("temp_workout_name", "Allenamento")
    
    return await start_training(update, context)


# === Allenamento === #

async def start_training(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Avvia allenamento"""
    query = update.callback_query
    await query.answer()
    
    context.user_data["current_index"] = 0
    context.user_data["current_series"] = 1
    context.user_data["current_superset_index"] = 0  # Per tracciare esercizio in superset
    context.user_data["session_weights"] = {}  # Per tracciare carichi usati in questa sessione
    context.user_data["exercises_completed"] = []  # Per salvare history
    
    await show_exercise(query, context)
    return WORKOUT_RUNNING

async def show_exercise(query, context):
    """Mostra esercizio corrente (gestisce anche superset)"""
    workout = context.user_data.get("workout", [])
    idx = context.user_data.get("current_index", 0)
    series = context.user_data.get("current_series", 1)
    superset_idx = context.user_data.get("current_superset_index", 0)
    
    if idx >= len(workout):
        # Allenamento completato
        return await end_training_summary(query, context, workout) # Chiamiamo una funzione di riepilogo a parte
    
    item = workout[idx]
    
    # *** MODIFICA: Gestione Superset (dizionario) ***
    if isinstance(item, dict) and item.get("type") == "superset":
        exercises = item["exercises"]
        exercise = exercises[superset_idx]
        is_superset = True
        superset_total_exercises = len(exercises)
        
        # Le serie sono quelle del contenitore superset, non dell'esercizio interno
        total_series = item.get("series") 
        # La pausa è quella del contenitore superset (usata solo alla fine del blocco)
        rest_time = item.get("rest") 
        
        superset_info = f"🔄 SUPERSET ({chr(97+superset_idx)}/{superset_total_exercises})"
        
    # *** GESTIONE ESERCIZIO SINGOLO ***
    else:
        exercise = item
        is_superset = False
        superset_info = ""
        total_series = exercise['series']
        rest_time = exercise['rest'] # Pausa dopo ogni serie
    
    # ... (Il resto del codice di visualizzazione rimane simile) ...
    
    progress = f"{idx + 1}/{len(workout)}"
    user_id = query.from_user.id
    
    # Ottieni ultimo carico
    current_weight = context.user_data.get("session_weights", {}).get(exercise['name'])
    if not current_weight:
        # Assumendo get_last_weight prende l'ultimo carico salvato
        current_weight = get_last_weight(user_id, exercise['name']) 
    
    weight_info = f"**{current_weight}**" if current_weight else "Non impostato"
    
    # Barra progresso più dettagliata
    progress_percent = int((idx / len(workout)) * 100)
    filled = int((idx / len(workout)) * 15)
    empty = 15 - filled
    progress_bar = "█" * filled + "░" * empty
    
    message = f"""🏋️ **{exercise['name']}**
{superset_info}

━━━━━━━━━━━━━━━━━━

📊 **Progresso Workout:** {progress_percent}%
{progress_bar} {progress}

💪 **Serie:** {series}/{total_series}

🔄 Ripetizioni: **{exercise['reps']}**
⏱️ Riposo: **{rest_time}s**
⚖️ Carico: {weight_info}

━━━━━━━━━━━━━━━━━━"""
    
    keyboard = [
        [InlineKeyboardButton("✅  Serie Completata", callback_data="series_done")],
        [InlineKeyboardButton("⚖️  Imposta Carico", callback_data="set_weight")],
        [InlineKeyboardButton("⏭️  Salta", callback_data="exercise_skip"),
         InlineKeyboardButton("🛑  Stop", callback_data="workout_stop")]
    ]
    
    await query.edit_message_text(message, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

async def start_rest_timer(update: Update, context: ContextTypes.DEFAULT_TYPE):

    """Inizia timer riposo dopo serie completata"""
    query = update.callback_query
    await query.answer()
    
    workout = context.user_data.get("workout", [])
    idx = context.user_data.get("current_index", 0)
    superset_idx = context.user_data.get("current_superset_index", 0)
    
    item = workout[idx]
    rest_time = 0 # Default: 0s, la logica imposta il riposo solo quando necessario
    
    # *** MODIFICA: Gestione Superset (dizionario) ***
    if isinstance(item, dict) and item.get("type") == "superset":
        exercises = item["exercises"]
        exercise = exercises[superset_idx]
        
        # 1. Traccia esercizio completato
        if exercise['name'] not in context.user_data.get("exercises_completed", []):
            context.user_data.setdefault("exercises_completed", []).append(exercise['name'])
        
        # 2. Passa al prossimo esercizio INTERNO (no riposo)
        superset_idx += 1
        if superset_idx < len(exercises):
            context.user_data["current_superset_index"] = superset_idx
            # NON c'è riposo, passa subito al prossimo esercizio del superset
            await show_exercise(query, context)
            return
        else:
            # 3. Superset completato, reset index e applica riposo UNICO
            context.user_data["current_superset_index"] = 0
            rest_time = item.get("rest", 90) # Usa la pausa del contenitore superset
            # Aggiorna la serie corrente (serve a timer_complete per avanzare)
            context.user_data["current_series"] = context.user_data.get("current_series", 1) 

    # *** GESTIONE ESERCIZIO SINGOLO ***
    else:
        exercise = item
        # Traccia esercizio completato
        if exercise['name'] not in context.user_data.get("exercises_completed", []):
            context.user_data.setdefault("exercises_completed", []).append(exercise['name'])
        rest_time = exercise.get("rest", 90) # Usa la pausa dell'esercizio singolo
    
    
    # 4. Se il riposo è > 0, avvia il timer.
    if rest_time > 0:
        context.user_data["timer_seconds"] = rest_time
        context.user_data["original_rest_time"] = rest_time
        context.user_data["timer_running"] = True
        
        # Avvia timer in background
        context.user_data["timer_task"] = asyncio.create_task(
            run_timer(query, context)
        )
    else:
        # Se il riposo è 0 (es. tra i singoli esercizi del superset), avanza.
        # Questo caso dovrebbe essere già gestito dall'IF Superset sopra.
        # Lo lasciamo qui come fallback se la logica superset cambia o fallisce.
        await timer_complete(query, context)

async def set_weight(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Chiedi carico per esercizio corrente (Gestisce Superset)"""
    query = update.callback_query
    await query.answer()
    
    workout = context.user_data.get("workout", [])
    idx = context.user_data.get("current_index", 0)
    # Recupera l'indice dell'esercizio NEL superset
    superset_idx = context.user_data.get("current_superset_index", 0) 
    user_id = query.from_user.id

    # === FIX: Trova l'esercizio corretto ===
    item = workout[idx] # Prende l'elemento corrente (può essere un ex. singolo o un superset)
    
    exercise = None
    # Controlla se è un superset
    if isinstance(item, dict) and item.get("type") == "superset":
        # È un superset, prendi l'esercizio specifico usando l'indice interno
        try:
            exercise = item["exercises"][superset_idx]
        except IndexError:
            logger.error(f"Errore Superset: Indice {superset_idx} non trovato.")
            await query.answer("Errore nel trovare l'esercizio del superset.", show_alert=True)
            return
    else:
        # È un esercizio normale
        exercise = item
    
    if not exercise:
        await query.answer("Errore: esercizio non trovato.", show_alert=True)
        return
    # ======================================

    # Da qui in poi, la funzione usa 'exercise' che ora è l'elemento corretto
    exercise_name = exercise['name'] # Questo ora funzionerà
    
    current_weight = context.user_data.get("session_weights", {}).get(exercise_name)
    if not current_weight:
        current_weight = get_last_weight(user_id, exercise_name)
    
    weight_text = f"Carico attuale: {current_weight}" if current_weight else "Nessun carico impostato"
    
    await query.edit_message_text(
        f"⚖️ Imposta carico per {exercise_name}\n\n{weight_text}\n\nInserisci il nuovo carico (es: 50kg o 50):",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("❌ Annulla", callback_data="cancel_weight")
        ]])
    )
    
    context.user_data["awaiting_weight"] = True
    context.user_data["weight_exercise"] = exercise_name # Salva il nome corretto

async def cancel_weight(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Annulla inserimento carico"""
    query = update.callback_query
    await query.answer()
    
    context.user_data["awaiting_weight"] = False
    await show_exercise(query, context)

async def run_timer(query, context):
    """Esegue countdown timer"""
    try:
        while context.user_data.get("timer_running"):
            # 1. Legge il valore corrente
            seconds = context.user_data.get("timer_seconds", 0)
            
            if seconds <= 0:
                await timer_complete(query, context)
                break
            
            # Barra progresso timer
            total_rest = context.user_data.get("original_rest_time", seconds)
            progress = int((seconds / total_rest) * 10) if total_rest > 0 else 0
            bar = "🟢" * progress + "⚪" * (10 - progress)
            
            keyboard = [
                [InlineKeyboardButton("➖ 15s", callback_data="timer_minus"),
                 InlineKeyboardButton("➕ 15s", callback_data="timer_plus")],
                [InlineKeyboardButton("⏭️  Salta Riposo", callback_data="skip_rest")]
            ]
            
            message = f"""⏱️ **TEMPO DI RIPOSO**

━━━━━━━━━━━━━━━━━━
{bar}

⏰ Tempo rimanente: **{seconds}s**
━━━━━━━━━━━━━━━━━━

💪 Preparati per la prossima serie!"""
            
            try:
                await query.edit_message_text(
                    message,
                    parse_mode="Markdown",
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
            except Exception as e:
                # Ignora errori se il messaggio non è cambiato
                logger.debug(f"Timer update error (normale): {e}")
            
            # 2. Dorme 1 secondo
            await asyncio.sleep(1)
            
            # === FIX ===
            # 3. Legge DI NUOVO il valore, nel caso 'adjust_timer' lo abbia modificato
            #    durante lo sleep(1).
            if context.user_data.get("timer_running"):
                # Legge il valore più aggiornato (potrebbe essere +15 o -15)
                current_seconds = context.user_data.get("timer_seconds", 0) 
                # Decrementa il valore aggiornato
                context.user_data["timer_seconds"] = current_seconds - 1
            # ===========
            
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.error(f"Errore timer: {e}")

async def adjust_timer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    action = query.data.split("_")[1]
    current_seconds = context.user_data.get("timer_seconds", 0)

    if action == "plus":
        context.user_data["timer_seconds"] = current_seconds + 15
        await query.answer("⏱️ +15 secondi")

    elif action == "minus":
        new_seconds = max(0, current_seconds - 15)
        context.user_data["timer_seconds"] = new_seconds
        await query.answer("⏱️ -15 secondi")

        if new_seconds <= 0:
            context.user_data["timer_running"] = False
            if "timer_task" in context.user_data:
                context.user_data["timer_task"].cancel()
            return await timer_complete(query, context)

    context.user_data["force_refresh"] = True

async def timer_complete(query, context):
    """Timer completato - avanza alla serie o esercizio successivo"""
    context.user_data["timer_running"] = False
    
    workout = context.user_data.get("workout", [])
    idx = context.user_data.get("current_index", 0)
    series = context.user_data.get("current_series", 1)
    
    if idx >= len(workout):
        return
    
    item = workout[idx]
    
    # *** MODIFICA: Determina serie totali in base al formato ***
    if isinstance(item, dict) and item.get("type") == "superset":
        total_series = item.get('series') # Prendi serie dal contenitore
    else:
        total_series = item['series']
    
    # ... (Il resto del codice di avanzamento serie/esercizio rimane invariato) ...
    
    # Se ci sono ancora serie da fare
    if series < total_series:
        context.user_data["current_series"] = series + 1
        context.user_data["current_superset_index"] = 0  # Reset per superset
        await show_exercise(query, context)
    else:
        # Serie completate, avanza all'esercizio successivo
        context.user_data["current_index"] = idx + 1
        context.user_data["current_series"] = 1
        context.user_data["current_superset_index"] = 0  # Reset per superset
        
        # ... (il blocco di recupero/sommario rimane invariato) ...
        
        next_idx = idx + 1
        if next_idx < len(workout):
            next_item = workout[next_idx]
            
            # Prepara info prossimo esercizio
            # *** MODIFICA: Gestione nuovo formato Superset (Dizionario) per anteprima ***
            if isinstance(next_item, dict) and next_item.get("type") == "superset":
                next_exercises = next_item.get('exercises', [])
                next_name = f"SUPERSET: {', '.join([ex['name'] for ex in next_exercises])}"
                next_series = next_item.get('series')
                next_reps = f"{next_exercises[0]['reps']}-{next_exercises[-1]['reps']}"
            else:
                next_name = next_item['name']
                next_series = next_item['series']
                next_reps = next_item['reps']
            
            # Nome esercizio completato
            if isinstance(item, dict) and item.get("type") == "superset":
                completed_name = f"SUPERSET ({len(item.get('exercises', []))} esercizi)"
            else:
                completed_name = item['name']
            
            message = f"""✅ **ESERCIZIO COMPLETATO!**
                        Quando sei pronto, clicca per continuare!"""
            
            keyboard = [[
                InlineKeyboardButton("▶️  Prossimo Esercizio", callback_data="next_exercise")
            ], [
                InlineKeyboardButton("🛑  Stop", callback_data="workout_stop")
            ]]
            
            await query.edit_message_text(
                message,
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        else:
            # Ultimo esercizio completato
            await show_exercise(query, context) # Chiama il riepilogo finale

async def next_exercise(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Passa all'esercizio successivo dopo recupero"""
    query = update.callback_query
    await query.answer()
    
    await show_exercise(query, context)

async def skip_rest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Chiedi conferma prima di saltare il riposo"""
    query = update.callback_query
    await query.answer()
    
    if "timer_task" in context.user_data:
        context.user_data["timer_task"].cancel()
    context.user_data["timer_running"] = False
    # =========================================
    
    keyboard = [[
        InlineKeyboardButton("✅  Sì, salta", callback_data="confirm_skip_rest"),
        InlineKeyboardButton("❌  No, continua", callback_data="cancel_skip_rest")
    ]]
    
    await query.edit_message_text(
        "⚠️ **SALTARE IL RIPOSO?**\n\nSei sicuro di voler saltare il tempo di riposo?",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def confirm_skip_rest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Conferma e salta il riposo"""
    query = update.callback_query
    await query.answer()
    
    context.user_data["timer_running"] = False
    if "timer_task" in context.user_data:
        context.user_data["timer_task"].cancel()
    
    await timer_complete(query, context)

async def cancel_skip_rest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Annulla lo skip e torna al timer"""
    query = update.callback_query
    await query.answer()
    
    # Il task è stato interrotto da 'skip_rest', ora lo riavviamo.
    context.user_data["timer_running"] = True
    context.user_data["timer_task"] = asyncio.create_task(
        run_timer(query, context)
    )


async def exercise_skip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Salta esercizio"""
    query = update.callback_query
    await query.answer()
    
    context.user_data["current_index"] = context.user_data.get("current_index", 0) + 1
    context.user_data["current_series"] = 1
    await show_exercise(query, context)

async def workout_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Conferma stop allenamento"""
    query = update.callback_query
    await query.answer()
    
    keyboard = [[
        InlineKeyboardButton("✅ Sì", callback_data="back_menu"),
        InlineKeyboardButton("❌ No", callback_data="back_to_exercise")
    ]]
    
    await query.edit_message_text(
        "⚠️ Annullare allenamento?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def back_to_exercise(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Torna all'esercizio"""
    query = update.callback_query
    await query.answer()
    await show_exercise(query, context)

async def back_to_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Torna al menu"""
    query = update.callback_query
    await query.answer()
    
    context.user_data.clear()
    
    await query.edit_message_text(
        """
💪 **Hey Brooo!** 💪

Sei pronto a sollevare un po' di ghisa? 🏋️‍♂️

Scegli un'opzione:
""",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("➕  Crea Nuova Scheda", callback_data="create")],
            [InlineKeyboardButton("📂  Le Mie Schede", callback_data="load")],
            [InlineKeyboardButton("📊  Storico Allenamenti", callback_data="history")]
        ])
    )
    return MENU


async def end_training_summary(query, context, workout):
    """Mostra riepilogo allenamento e salva history."""
    
    user_id = query.from_user.id
    workout_name = context.user_data.get("workout_name", "Allenamento")
    exercises_done = context.user_data.get("exercises_completed", [])
    weights_used = context.user_data.get("session_weights", {})
    
    # === FIX: DE-COMMENTA QUESTA RIGA ===
    # Salva history (Assumendo che questa funzione gestisca il salvataggio)
    save_workout_history(user_id, workout_name, exercises_done, weights_used)
    # ====================================
    
    # Calcola statistiche (gestisce superset)
    total_series = 0
    total_reps = 0
    for item in workout:
        # *** MODIFICA: Gestione nuovo formato Superset (Dizionario) ***
        if isinstance(item, dict) and item.get("type") == "superset":
            exercises = item.get('exercises', [])
            series = item.get('series', 0)
            total_series += series
            # Le ripetizioni totali sono la somma (serie * reps) di ogni esercizio nel superset
            total_reps += sum(series * ex['reps'] for ex in exercises)
        # *** GESTIONE ESERCIZIO SINGOLO ***
        else:
            total_series += item['series']
            total_reps += item['series'] * item['reps']
    
    # Frasi motivazionali random
    motivational_phrases = [
        "💪 Beast mode completato!",
        "🔥 Hai dato tutto, campione!",
        "⚡ Sessione devastante!",
        "🏆 Sei una macchina!",
        "💥 Workout distrutto!",
        "👑 Dominazione totale!"
    ]
    motivation = random.choice(motivational_phrases)
    
    summary = f"""✅ **{motivation}**

━━━━━━━━━━━━━━━━━━
📋 **Scheda:** {workout_name}
━━━━━━━━━━━━━━━━━━

✅ Esercizi: **{len(exercises_done)}**
💪 Serie totali: **{total_series}**
🔄 Ripetizioni: **{total_reps}**

"""
    
    # Mostra carichi usati
    if weights_used:
        summary += "⚖️ **CARICHI UTILIZZATI:**\n"
        for ex_name, weight in weights_used.items():
            summary += f"  • {ex_name}: **{weight}**\n"
        summary += "\n"
    
    summary += f"🗓️ {datetime.now().strftime('%d/%m/%Y ore %H:%M')}"
    
    await query.edit_message_text(
        summary,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🏠  Torna al Menu", callback_data="back_menu")
        ]])
    )
    # Ritorno non necessario, ma puoi usarlo se vuoi tornare al MENU
    return MENU # Assumendo che il ConversationHandler gestisca l'uscita da WORKOUT_RUNNING

def main():
    """Avvia il bot"""
    app = Application.builder().token(TOKEN).build()
    
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            MENU: [
                CallbackQueryHandler(create_workout, pattern="^create$"),
                CallbackQueryHandler(load_workout, pattern="^load$"),
                CallbackQueryHandler(load_selected_workout, pattern="^load_"),
                CallbackQueryHandler(show_workout_actions, pattern="^actions_"),
                CallbackQueryHandler(edit_workout_load, pattern="^edit_"),
                CallbackQueryHandler(confirm_start_workout, pattern="^confirm_start_workout$"),
                CallbackQueryHandler(show_history, pattern="^history$"),
                CallbackQueryHandler(show_history_details, pattern="^history_details$"),
                CallbackQueryHandler(delete_workout, pattern="^delete_(?!confirm)"),
                CallbackQueryHandler(confirm_delete, pattern="^confirm_delete_"),
                CallbackQueryHandler(back_to_menu, pattern="^back_menu$"),
            ],
            CREATING_WORKOUT: [
                CallbackQueryHandler(select_exercise, pattern="^add_(?!custom)"),
                CallbackQueryHandler(add_custom_exercise, pattern="^add_custom_exercise$"),
                CallbackQueryHandler(select_series, pattern="^series_"),
                CallbackQueryHandler(select_reps, pattern="^reps_"),
                CallbackQueryHandler(select_rest, pattern="^rest_"),
                CallbackQueryHandler(start_superset, pattern="^start_superset$"),
                CallbackQueryHandler(set_superset_series, pattern="^superset_series_"),
                CallbackQueryHandler(set_superset_rest, pattern="^superset_rest_"),
                CallbackQueryHandler(complete_superset, pattern="^complete_superset$"),
                CallbackQueryHandler(cancel_superset, pattern="^cancel_superset$"),
                CallbackQueryHandler(start_training, pattern="^start_training$"),
                CallbackQueryHandler(save_workout, pattern="^save_workout$"),
                CallbackQueryHandler(continue_to_reps, pattern="^continue_to_reps$"),
                CallbackQueryHandler(continue_to_rest, pattern="^continue_to_rest$"),
                CallbackQueryHandler(continue_add_exercises, pattern="^continue_add_exercises$"),
                CallbackQueryHandler(back_to_exercise_selection, pattern="^back_to_exercise_selection$"),
                CallbackQueryHandler(delete_exercise_prompt, pattern="^delete_exercise_flow$"),
                CallbackQueryHandler(delete_exercise, pattern="^del_ex_\\d+$|^cancel_delete$"),
                CallbackQueryHandler(back_to_menu, pattern="^back_menu$"),
                CallbackQueryHandler(reorder_start, pattern="^reorder_start$"),
                CallbackQueryHandler(reorder_select_source, pattern="^reorder_source_"),
                CallbackQueryHandler(reorder_select_destination, pattern="^reorder_dest_"),
                CallbackQueryHandler(reorder_cancel, pattern="^reorder_cancel$"),
            ],
            WORKOUT_RUNNING: [
                CallbackQueryHandler(start_rest_timer, pattern="^series_done$"),
                CallbackQueryHandler(adjust_timer, pattern="^timer_(plus|minus)$"),
                CallbackQueryHandler(skip_rest, pattern="^skip_rest$"),
                CallbackQueryHandler(confirm_skip_rest, pattern="^confirm_skip_rest$"),
                CallbackQueryHandler(cancel_skip_rest, pattern="^cancel_skip_rest$"),
                CallbackQueryHandler(next_exercise, pattern="^next_exercise$"),
                CallbackQueryHandler(exercise_skip, pattern="^exercise_skip$"),
                CallbackQueryHandler(workout_stop, pattern="^workout_stop$"),
                CallbackQueryHandler(set_weight, pattern="^set_weight$"),
                CallbackQueryHandler(cancel_weight, pattern="^cancel_weight$"),
                CallbackQueryHandler(back_to_exercise, pattern="^back_to_exercise$"),
                CallbackQueryHandler(back_to_menu, pattern="^back_menu$"),
            ],
        },
        fallbacks=[CommandHandler("start", start)],
    )
    
    app.add_handler(conv_handler)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_input))
    app.run_polling()

if __name__ == "__main__":
    main()