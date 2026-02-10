import sys
import json
import os
import calendar
import uuid
import random
import threading
from datetime import date, datetime, timedelta
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QLabel, QGridLayout, QStackedWidget,
                             QScrollArea, QFrame, QDialog, QTextEdit, QLineEdit,
                             QDateEdit, QRadioButton, QButtonGroup, QMessageBox,
                             QCheckBox, QTimeEdit, QComboBox, QGraphicsDropShadowEffect)
from PyQt6.QtCore import (Qt, QRectF, pyqtSignal, QDate, QSize, QTime, 
                          QPropertyAnimation, QEasingCurve, QRect, QTimer, QThread)
from PyQt6.QtGui import QColor, QPainter, QBrush, QFont, QPen, QIcon, QPainterPath

# --- 库引入 (容错) ---
try:
    import chinese_calendar as holiday
except ImportError:
    holiday = None

try:
    from zhdate import ZhDate
except ImportError:
    ZhDate = None

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


# ==========================================
# ⚠️ AI 配置区域 (DeepSeek 版本)
# ==========================================
AI_CONFIG = {
    # 你的 API Key (建议重新生成以保安全)
    "api_key": "sk-368ee3df7ddc4172bf1298e4da93505b",
    
    # DeepSeek 官方 API 地址
    "base_url": "https://api.deepseek.com",
    
    # DeepSeek V3 模型名称 (通用对话)
    "model": "deepseek-chat"
}


def get_app_path():
    """获取应用程序的真实路径"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    else:
        return os.path.dirname(os.path.abspath(__file__))

# ==========================================
# 0. 数据管理
# ==========================================
class PlanManager:
    def __init__(self, filename="plans.json"):
        self.filename = os.path.join(get_app_path(), filename) 
        self.data = self.load_data()

    def load_data(self):
        if not os.path.exists(self.filename): return {}
        try:
            with open(self.filename, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            has_changed = False
            for date_str, plan_list in data.items():
                for plan in plan_list:
                    if 'id' not in plan: plan['id'] = str(uuid.uuid4()); has_changed = True
                    if 'timestamp' not in plan: plan['timestamp'] = "00:00"; has_changed = True
                    if 'completed' not in plan: plan['completed'] = False; has_changed = True
                    if 'time' not in plan: plan['time'] = ""; has_changed = True
                    if 'priority' in plan: del plan['priority']; has_changed = True
                    if 'date_range' not in plan: plan['date_range'] = [date_str]; has_changed = True
            
            if has_changed:
                with open(self.filename, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            return data
        except Exception as e:
            print(f"读取数据出错: {e}")
            return {}

    def save_data(self):
        try:
            with open(self.filename, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception as e: print(e)

    def add_plan(self, date_list, content, color, tags, time=""):
        if not date_list: return None
        plan_id = str(uuid.uuid4())
        # 确保 date_list 里的元素是字符串格式，如果是 date 对象则转换
        cleaned_dates = []
        for d in date_list:
            if isinstance(d, (date, datetime)):
                cleaned_dates.append(str(d))
            elif isinstance(d, str):
                cleaned_dates.append(d)
        
        date_range_str = sorted(cleaned_dates)
        
        common_data = {
            "id": plan_id, "content": content, "color": color, "tags": tags,
            "timestamp": datetime.now().strftime("%H:%M"), "completed": False,
            "time": time, "date_range": date_range_str 
        }

        for date_str in date_range_str:
            if date_str not in self.data: self.data[date_str] = []
            self.data[date_str].append(common_data.copy())
            self.data[date_str].sort(key=lambda x: x['id'])
            
        self.save_data()
        return plan_id

    def update_plan(self, original_date, plan_id, content, color, tags, new_date_list, time=""):
        old_plan = None
        if original_date in self.data:
            for p in self.data[original_date]:
                if p['id'] == plan_id: old_plan = p; break
        
        if old_plan:
            old_range = old_plan.get('date_range', [original_date])
            for d_str in old_range:
                if d_str in self.data:
                    self.data[d_str] = [x for x in self.data[d_str] if x['id'] != plan_id]
                    if not self.data[d_str]: del self.data[d_str]

        created_time = old_plan['timestamp'] if old_plan else datetime.now().strftime("%H:%M")
        is_completed = old_plan['completed'] if old_plan else False
        
        cleaned_dates = []
        for d in new_date_list:
            if isinstance(d, (date, datetime)): cleaned_dates.append(str(d))
            elif isinstance(d, str): cleaned_dates.append(d)
        new_range_str = sorted(cleaned_dates)
        
        new_data = {
            "id": plan_id, "content": content, "color": color, "tags": tags,
            "timestamp": created_time, "completed": is_completed,
            "time": time, "date_range": new_range_str
        }

        for date_str in new_range_str:
            if date_str not in self.data: self.data[date_str] = []
            self.data[date_str].append(new_data.copy())
            self.data[date_str].sort(key=lambda x: x['id'])

        self.save_data()

    def delete_plan(self, date_str, plan_id):
        target_range = [date_str]
        if date_str in self.data:
            for p in self.data[date_str]:
                if p['id'] == plan_id:
                    target_range = p.get('date_range', [date_str])
                    break
        for d_str in target_range:
            if d_str in self.data:
                self.data[d_str] = [x for x in self.data[d_str] if x['id'] != plan_id]
                if not self.data[d_str]: del self.data[d_str]
        self.save_data()

    def toggle_complete(self, date_str, plan_id):
        target_range = [date_str]
        new_status = False
        if date_str in self.data:
            for p in self.data[date_str]:
                if p['id'] == plan_id:
                    target_range = p.get('date_range', [date_str])
                    new_status = not p['completed']
                    break
        for d_str in target_range:
            if d_str in self.data:
                for p in self.data[d_str]:
                    if p['id'] == plan_id: p['completed'] = new_status
        self.save_data()
        return new_status

    def get_plans(self, date_str):
        plans = self.data.get(date_str, [])
        plans.sort(key=lambda x: x['id'])
        return plans

DATA_MGR = PlanManager()

# ==========================================
# 颜色配置
# ==========================================
class ColorPalette:
    PRESET_COLORS = [
        ("#38BDF8", "天蓝"), ("#EF4444", "玫红"), ("#F59E0B", "橙黄"),
        ("#10B981", "翠绿"), ("#A855F7", "紫罗兰"), ("#EC4899", "粉红"),
        ("#06B6D4", "青色"), ("#F97316", "橘红"), ("#8B5CF6", "靛紫"),
        ("#14B8A6", "青绿"), ("#F43F5E", "玫瑰"), ("#84CC16", "柠檬绿"),
        ("#6366F1", "靛蓝"), ("#D946EF", "洋红"), ("#0EA5E9", "天蓝2"),
    ]
    
    @staticmethod
    def get_random_color():
        hue = random.randint(0, 360)
        saturation = random.randint(70, 100)
        lightness = random.randint(55, 75)
        
        c = (1 - abs(2 * lightness/100 - 1)) * saturation/100
        x = c * (1 - abs((hue / 60) % 2 - 1))
        m = lightness/100 - c/2
        
        if 0 <= hue < 60: r, g, b = c, x, 0
        elif 60 <= hue < 120: r, g, b = x, c, 0
        elif 120 <= hue < 180: r, g, b = 0, c, x
        elif 180 <= hue < 240: r, g, b = 0, x, c
        elif 240 <= hue < 300: r, g, b = x, 0, c
        else: r, g, b = c, 0, x
        
        r, g, b = int((r + m) * 255), int((g + m) * 255), int((b + m) * 255)
        return f"#{r:02x}{g:02x}{b:02x}"

# ==========================================
# AI Agent Worker (新加)
# ==========================================
class AgentWorker(QThread):
    response_signal = pyqtSignal(str)      # 返回 AI 的文本回复
    action_signal = pyqtSignal(dict)       # 返回 AI 解析出的动作
    error_signal = pyqtSignal(str)

    def __init__(self, user_input, history=None):
        super().__init__()
        self.user_input = user_input
        self.history = history or []

    def run(self):
        if not OpenAI or AI_CONFIG["api_key"] == "YOUR_API_KEY_HERE":
            self.error_signal.emit("❌ 请先安装 OpenAI 库并在代码中配置 API Key。")
            return

        try:
            client = OpenAI(api_key=AI_CONFIG["api_key"], base_url=AI_CONFIG["base_url"])
            
            # System Prompt: 注入当前日期，非常关键
            today_str = date.today().strftime('%Y-%m-%d')
            weekday_str = calendar.day_name[date.today().weekday()]
            
            system_prompt = f"""
            你是一个高效的日程管理助手。今天是 {today_str} ({weekday_str})。
            
            如果用户的意图是“添加计划”、“安排日程”等：
            1. 根据当前日期推断具体的日期（如“下周三”是哪一天）。
            2. 提取内容、时间、标签。
            3. 必须调用 'add_plan_tool' 工具。

            如果用户只是闲聊或询问，请直接用文本简短回复。
            """

            tools = [{
                "type": "function",
                "function": {
                    "name": "add_plan_tool",
                    "description": "添加一个新的日程计划",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "content": {"type": "string", "description": "计划的核心内容"},
                            "date_list": {
                                "type": "array", 
                                "items": {"type": "string", "format": "date"},
                                "description": "日期字符串列表，格式 YYYY-MM-DD，如 ['2026-02-12']"
                            },
                            "time": {"type": "string", "description": "时间，格式 HH:MM，如 14:30。如果未指定则留空"},
                            "tags": {"type": "string", "description": "标签，如 工作, 学习, 生活"}
                        },
                        "required": ["content", "date_list"]
                    }
                }
            }]

            messages = [{"role": "system", "content": system_prompt}] + self.history + [{"role": "user", "content": self.user_input}]

            response = client.chat.completions.create(
                model=AI_CONFIG["model"],
                messages=messages,
                tools=tools,
                tool_choice="auto"
            )

            msg = response.choices[0].message

            # 检查是否有工具调用
            if msg.tool_calls:
                # 获取第一个工具调用
                tool_call = msg.tool_calls[0]
                if tool_call.function.name == "add_plan_tool":
                    args = json.loads(tool_call.function.arguments)
                    self.action_signal.emit(args)
                    self.response_signal.emit(f"✅ 已为您创建计划：{args.get('content')}")
            else:
                self.response_signal.emit(msg.content)

        except Exception as e:
            self.error_signal.emit(f"API 请求失败: {str(e)}")

# ==========================================
# AI 聊天窗口 (新加)
# ==========================================
class ChatDialog(QDialog):
    plan_added = pyqtSignal() # 信号：通知主窗口刷新

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.resize(380, 520)
        self.setStyleSheet("background-color: #0F172A; border: 1px solid #334155; border-radius: 12px;")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        # 标题栏
        h = QHBoxLayout()
        title = QLabel("🤖 AI 助手")
        title.setStyleSheet("color: #38BDF8; font-size: 16px; font-weight: bold; border: none;")
        close_btn = QPushButton("×")
        close_btn.clicked.connect(self.close)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet("color: #94A3B8; border: none; font-size: 20px; font-weight: bold; background:transparent;")
        h.addWidget(title); h.addStretch(); h.addWidget(close_btn)
        layout.addLayout(h)

        # 聊天记录区
        self.chat_area = QTextEdit()
        self.chat_area.setReadOnly(True)
        self.chat_area.setStyleSheet("""
            QTextEdit { background: #1E293B; color: #E2E8F0; border-radius: 8px; padding: 10px; border: none; font-size: 13px; }
        """)
        layout.addWidget(self.chat_area)

        # 输入区
        input_layout = QHBoxLayout()
        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("例：这周六上午10点去打球...")
        self.input_box.returnPressed.connect(self.send_msg)
        self.input_box.setStyleSheet("background: #0F172A; color: white; border: 1px solid #475569; padding: 8px; border-radius: 8px;")
        
        send_btn = QPushButton("发送")
        send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        send_btn.clicked.connect(self.send_msg)
        send_btn.setStyleSheet("background: #0EA5E9; color: white; border: none; border-radius: 8px; padding: 8px 16px; font-weight:bold;")
        
        input_layout.addWidget(self.input_box)
        input_layout.addWidget(send_btn)
        layout.addLayout(input_layout)
        
        self.history = [] 
        self.append_sys_msg("👋 你好！我是你的日程助手。告诉我你想安排什么？")

    def send_msg(self):
        text = self.input_box.text().strip()
        if not text: return
        
        self.append_msg("Me", text)
        self.input_box.clear()
        self.input_box.setDisabled(True) 
        self.input_box.setPlaceholderText("思考中...")

        self.worker = AgentWorker(text, self.history)
        self.worker.response_signal.connect(self.on_response)
        self.worker.action_signal.connect(self.on_action)
        self.worker.error_signal.connect(self.on_error)
        self.worker.finished.connect(self.on_finished)
        self.worker.start()

    def append_msg(self, role, text):
        color = "#38BDF8" if role == "AI" else "#A855F7"
        name = "AI" if role == "AI" else "我"
        align = "left" if role == "AI" else "right"
        html = f'<div style="text-align:{align}; margin-bottom:8px;"><span style="color:{color}; font-weight:bold; font-size:11px;">{name}</span><br><span style="color:#E2E8F0;">{text}</span></div>'
        self.chat_area.append(html)
        self.history.append({"role": "assistant" if role=="AI" else "user", "content": text})
        
    def append_sys_msg(self, text):
        html = f'<div style="text-align:center; margin-bottom:10px; color:#64748B; font-size:11px;">{text}</div>'
        self.chat_area.append(html)

    def on_response(self, text):
        self.append_msg("AI", text)

    def on_error(self, text):
        self.append_sys_msg(text)

    def on_action(self, data):
        try:
            # 执行添加计划
            color = ColorPalette.get_random_color()
            DATA_MGR.add_plan(
                date_list=data.get('date_list'),
                content=data.get('content'),
                color=color,
                tags=data.get('tags', 'AI生成'),
                time=data.get('time', '')
            )
            self.plan_added.emit() # 发送信号给主窗口
        except Exception as e:
            self.append_sys_msg(f"添加失败: {e}")

    def on_finished(self):
        self.input_box.setDisabled(False)
        self.input_box.setPlaceholderText("输入内容...")
        self.input_box.setFocus()

# ==========================================
# 1. 基础组件
# ==========================================
class GridBtn(QPushButton):
    def __init__(self, text, is_selected=False, is_current=False):
        super().__init__(text)
        self.setFixedSize(100, 70); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.is_selected = is_selected; self.is_current = is_current
    def paintEvent(self, e):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg=Qt.GlobalColor.transparent; tc=QColor("#E2E8F0")
        if self.is_selected: bg=QColor("#0EA5E9"); tc=Qt.GlobalColor.white
        elif self.is_current: bg=QColor("#1E293B"); tc=QColor("#38BDF8")
        elif self.underMouse(): bg=QColor("#334155")
        if bg!=Qt.GlobalColor.transparent:
            p.setBrush(QBrush(bg)); p.setPen(Qt.PenStyle.NoPen); p.drawRoundedRect(self.rect(), 10, 10)
        p.setPen(tc); f=QFont("Microsoft YaHei", 14)
        if self.is_selected or self.is_current: f.setBold(True)
        p.setFont(f); p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())

# ==========================================
# 2. 计划卡片
# ==========================================
class PlanCard(QFrame):
    clicked = pyqtSignal(dict); completed_changed = pyqtSignal(str, str, bool)
    def __init__(self, plan_data, date_str):
        super().__init__(); self.plan_data=plan_data; self.date_str=date_str
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        op = "0.5" if plan_data.get('completed',False) else "1"
        dr = plan_data.get('date_range', [date_str]); bw = "5px" if len(dr)>1 else "4px"
        self.setStyleSheet(f"QFrame {{ background-color: #1E293B; border-radius: 10px; border-left: {bw} solid {plan_data['color']}; opacity: {op}; }} QFrame:hover {{ background-color: #334155; border-left: 6px solid {plan_data['color']}; }}")
        l=QVBoxLayout(self); l.setContentsMargins(12,10,12,10); top=QHBoxLayout()
        
        self.chk=QCheckBox(); self.chk.setChecked(plan_data.get('completed',False))
        self.chk.setStyleSheet(f"""
            QCheckBox::indicator {{ width:18px; height:18px; border-radius:9px; border:2px solid {plan_data['color']}; background: transparent; }} 
            QCheckBox::indicator:checked {{ background:{plan_data['color']}; }}
        """)
        self.chk.clicked.connect(self.on_chk); self.chk.clicked.connect(lambda: self.chk.setChecked(not self.chk.isChecked()))
        top.addWidget(self.chk)
        
        tags = plan_data.get('tags','') or "计划"
        if len(dr)>1: tags += f" ({len(dr)}天)"
        tag=QLabel(tags); tag.setStyleSheet(f"color:{plan_data['color']}; font-weight:bold; background:transparent; font-size:12px; border:none;")
        top.addWidget(tag); top.addStretch()
        tm = plan_data.get('time','') or plan_data.get('timestamp','')
        if tm: tl=QLabel(f"🕐 {tm}"); tl.setStyleSheet("color:#64748B; font-size:11px; background:transparent; border:none;"); top.addWidget(tl)
        
        c=QLabel(plan_data['content']); c.setWordWrap(True)
        st="color:#E2E8F0; background:transparent; padding:4px 0; border:none;"
        if plan_data.get('completed',False): st+=" text-decoration:line-through; color:#64748B;"
        c.setStyleSheet(st); l.addLayout(top); l.addWidget(c)

    def on_chk(self):
        if QApplication.instance().mouseButtons() == Qt.MouseButton.LeftButton:
            pid = self.plan_data.get('id')
            if pid:
                ns = DATA_MGR.toggle_complete(self.date_str, pid)
                self.plan_data['completed'] = ns; self.completed_changed.emit(self.date_str, pid, ns)
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self.chk.geometry().contains(e.pos()): self.clicked.emit(self.plan_data)

# ==========================================
# 3. 日历方块
# ==========================================
class DayCell(QPushButton):
    doubleClicked = pyqtSignal(date)

    def __init__(self, day_date, is_current_month, is_selected, layout_info=None):
        super().__init__()
        self.day_date = day_date; self.is_current_month = is_current_month
        self.is_selected = is_selected; self.is_multi_selected = False
        self.setFixedSize(58, 68); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.is_today = (day_date == date.today())
        
        self.plans = DATA_MGR.get_plans(str(day_date))
        self.layout_info = layout_info or {} 
        
        self.prev_plans = DATA_MGR.get_plans(str(day_date - timedelta(days=1)))
        self.next_plans = DATA_MGR.get_plans(str(day_date + timedelta(days=1)))
        
        self.is_on_holiday = False; self.is_workday = False
        if holiday:
            try: self.is_on_holiday = holiday.is_holiday(day_date); self.is_workday = holiday.is_workday(day_date)
            except: pass
        self.lunar_text = self.get_lunar_text(day_date)

    def set_multi_selected(self, s): self.is_multi_selected = s; self.update()
    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton: self.doubleClicked.emit(self.day_date)
        super().mouseDoubleClickEvent(e)

    def get_lunar_text(self, d):
        if d.month==1 and d.day==1: return "元旦"
        if d.month==5 and d.day==1: return "劳动节"
        if d.month==10 and d.day==1: return "国庆"
        if ZhDate:
            try:
                dt=datetime(d.year,d.month,d.day); ld=ZhDate.from_datetime(dt); lm,lday=ld.lunar_month,ld.lunar_day
                if lm==1 and lday==1: return "春节"
                if lday==1: return ["正月","二月","三月","四月","五月","六月","七月","八月","九月","十月","冬月","腊月"][lm-1]
                if lday<=10: return "初"+"一二三四五六七八九十"[lday-1]
                if lday<20: return "十"+"一二三四五六七八九十"[lday-11]
                if lday==20: return "二十"
                if lday<30: return "廿"+"一二三四五六七八九十"[lday-21]
                return "三十"
            except: pass
        return str(d.day)

    def paintEvent(self, e):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        bg = Qt.GlobalColor.transparent
        if self.is_multi_selected: bg = QColor("#7C3AED")
        elif self.is_selected: bg = QColor("#0EA5E9")
        elif self.is_today: bg = QColor("#1E40AF")
        elif self.underMouse(): bg = QColor("#1E293B")
        
        if bg != Qt.GlobalColor.transparent:
            p.setBrush(QBrush(bg)); p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(self.rect().adjusted(2,2,-2,-2), 8, 8)

        dc = QColor("#E2E8F0"); lc = QColor("#94A3B8")
        if (self.is_today or self.is_selected or self.is_multi_selected) and not self.is_current_month: dc = QColor("#94A3B8")
        elif self.is_today and not self.is_selected: dc=Qt.GlobalColor.white; lc=QColor(255,255,255,200)
        elif self.is_selected or self.is_multi_selected: dc=Qt.GlobalColor.white; lc=QColor(255,255,255,230)
        elif not self.is_current_month: dc=QColor("#475569"); lc=QColor("#334155")
        elif self.day_date.weekday()>=5: dc=QColor("#64748B")

        p.setPen(dc); f=QFont("Segoe UI", 14)
        if self.is_today or self.is_selected or self.is_multi_selected: f.setBold(True)
        p.setFont(f); p.drawText(QRectF(0, 4, 58, 24), Qt.AlignmentFlag.AlignCenter, str(self.day_date.day))
        
        p.setPen(lc); f2=QFont("Microsoft YaHei", 8)
        if self.lunar_text in ["春节","国庆","元旦"] or self.is_on_holiday: f2.setBold(True)
        if not self.is_today and not self.is_selected and not self.is_multi_selected and (self.is_on_holiday or self.lunar_text in ["春节","国庆"]): p.setPen(QColor("#F87171"))
        p.setFont(f2); p.drawText(QRectF(0, 26, 58, 14), Qt.AlignmentFlag.AlignCenter, self.lunar_text)

        bt=""; bb=None
        if self.is_workday and self.day_date.weekday()>=5: bt="班"; bb=QColor("#475569")
        elif self.is_on_holiday and self.day_date.weekday()<5: bt="休"; bb=QColor("#EF4444")
        if bt:
            p.setBrush(QBrush(bb)); p.setPen(Qt.PenStyle.NoPen); p.drawRoundedRect(43,3,12,12,3,3)
            p.setPen(Qt.GlobalColor.white); f3=QFont("Microsoft YaHei", 7); f3.setBold(True); p.setFont(f3)
            p.drawText(QRectF(43,3,12,12), Qt.AlignmentFlag.AlignCenter, bt)

        if self.plans:
            y_start = 62; bar_h = 3; gap = 1; max_rows = 3
            visible_plans = [p for p in self.plans if self.layout_info.get(p['id'], 999) < max_rows]
            for plan in visible_plans:
                pid = plan['id']; c = QColor(plan['color'])
                if plan.get('completed', False): c.setAlpha(100)
                p.setBrush(QBrush(c)); p.setPen(Qt.PenStyle.NoPen)
                row_idx = self.layout_info.get(pid, 0)
                cur_y = y_start - (row_idx * (bar_h + gap))
                has_prev = any(x['id'] == pid for x in self.prev_plans)
                has_next = any(x['id'] == pid for x in self.next_plans)
                
                if has_prev and has_next: p.drawRect(QRectF(0, cur_y, 58, bar_h)) 
                elif has_prev: p.drawRoundedRect(QRectF(0, cur_y, 52, bar_h), 1.5, 1.5); p.drawRect(QRectF(0, cur_y, 10, bar_h)) 
                elif has_next: p.drawRoundedRect(QRectF(6, cur_y, 52, bar_h), 1.5, 1.5); p.drawRect(QRectF(48, cur_y, 10, bar_h)) 
                else: p.drawRoundedRect(QRectF(6, cur_y, 46, bar_h), 1.5, 1.5) 

            if len(self.plans) > max_rows: p.setBrush(QBrush(QColor("#94A3B8"))); p.drawEllipse(27, 44, 3, 3)

# ==========================================
# 4. 编辑弹窗
# ==========================================
class PlanDialog(QDialog):
    def __init__(self, parent=None, date_list=None, plan_data=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setStyleSheet("background-color: rgba(15, 23, 42, 250);")
        self.resize(380, 500)
        self.date_list = date_list or [date.today()]
        self.plan_data = plan_data; self.is_edit_mode = plan_data is not None
        self.sel_color = plan_data['color'] if self.is_edit_mode else ColorPalette.PRESET_COLORS[0][0]
        self.init_ui()

    def init_ui(self):
        l = QVBoxLayout(self); l.setContentsMargins(0,0,0,0)
        cnt = QFrame(); cnt.setStyleSheet("QFrame { background-color: #1E293B; border-radius: 16px; border: 1px solid #334155; }")
        l.addWidget(cnt); f = QVBoxLayout(cnt); f.setContentsMargins(24,24,24,24); f.setSpacing(14)

        lbl = QLabel("✏️ 编辑计划" if self.is_edit_mode else "📝 新建计划")
        lbl.setStyleSheet("color: #F1F5F9; font-size: 18px; font-weight: bold; border:none;"); f.addWidget(lbl)

        if len(self.date_list) > 1:
            dl = QLabel(f"📅 范围: {self.date_list[0]} 至 {self.date_list[-1]} ({len(self.date_list)}天)")
            dl.setStyleSheet("color:#0EA5E9; font-size: 12px; padding: 8px; background: #0F172A; border-radius: 6px; border:none;")
            dl.setWordWrap(True); f.addWidget(dl)
        else:
            f.addWidget(QLabel("📅 日期", styleSheet="color:#94A3B8; font-size: 13px; border:none;"))
            self.de = QDateEdit(self.date_list[0]); self.de.setCalendarPopup(True); self.de.setDisplayFormat("yyyy年MM月dd日")
            self.de.setStyleSheet("QDateEdit { background: #0F172A; color: white; border: 1px solid #475569; padding: 8px 12px; border-radius: 8px; }")
            f.addWidget(self.de)

        tl = QHBoxLayout(); tl.addWidget(QLabel("🕐 时间", styleSheet="color:#94A3B8; font-size: 13px; border:none;"))
        self.te = QTimeEdit(); self.te.setDisplayFormat("HH:mm")
        if self.is_edit_mode and self.plan_data.get('time'):
            try: h,m=map(int, self.plan_data['time'].split(':')); self.te.setTime(QTime(h,m))
            except: self.te.setTime(QTime.currentTime())
        else: self.te.setTime(QTime.currentTime())
        self.te.setStyleSheet("QTimeEdit { background: #0F172A; color: white; border: 1px solid #475569; padding: 8px 12px; border-radius: 8px; }")
        tl.addWidget(self.te); tl.addStretch(); f.addLayout(tl)

        ch = QHBoxLayout(); ch.addWidget(QLabel("🎨 颜色", styleSheet="color:#94A3B8; font-size: 13px; border:none;"))
        self.cp = QFrame(); self.cp.setFixedSize(20,20); self.upd_cp(); ch.addWidget(self.cp)
        
        br = QPushButton("🎲 随机"); br.clicked.connect(self.rnd_col); br.setStyleSheet("QPushButton { background: #334155; color: #94A3B8; border: none; border-radius: 6px; padding: 4px 12px; }")
        ch.addWidget(br); ch.addStretch(); f.addLayout(ch)

        cg = QGridLayout(); cg.setSpacing(8); self.bg = QButtonGroup(self)
        for i,(hc,n) in enumerate(ColorPalette.PRESET_COLORS):
            r=QRadioButton(); r.setToolTip(n)
            r.setStyleSheet(f"QRadioButton::indicator {{ width: 28px; height: 28px; border-radius: 14px; background-color: {hc}; border: 2px solid #1E293B; }} QRadioButton::indicator:checked {{ border: 3px solid white; width: 26px; height: 26px; }}")
            self.bg.addButton(r, i); cg.addWidget(r, i//5, i%5)
            if hc==self.sel_color: r.setChecked(True)
        self.bg.idClicked.connect(self.on_ps_col); f.addLayout(cg)

        f.addWidget(QLabel("🏷️ 标签", styleSheet="color:#94A3B8; font-size: 13px; border:none;"))
        self.tg = QLineEdit(); self.tg.setPlaceholderText("标签...")
        if self.is_edit_mode: self.tg.setText(self.plan_data.get('tags',''))
        self.tg.setStyleSheet("background: #0F172A; color: white; border: 1px solid #475569; padding: 8px; border-radius: 8px;")
        f.addWidget(self.tg)

        f.addWidget(QLabel("📄 内容", styleSheet="color:#94A3B8; font-size: 13px; border:none;"))
        self.ct = QTextEdit(); self.ct.setPlaceholderText("内容...")
        if self.is_edit_mode: self.ct.setText(self.plan_data['content'])
        self.ct.setStyleSheet("background: #0F172A; color: white; border: 1px solid #475569; padding: 8px; border-radius: 8px;")
        self.ct.setMinimumHeight(80); f.addWidget(self.ct)

        bb = QHBoxLayout(); bb.setSpacing(12)
        if self.is_edit_mode:
            bd = QPushButton("🗑 删除"); bd.clicked.connect(self.do_del)
            bd.setStyleSheet("color: #EF4444; background: transparent; border: 1px solid #EF4444; border-radius: 8px; padding: 8px 16px; font-weight: bold;")
            bb.addWidget(bd)
        else:
            bc = QPushButton("取消"); bc.clicked.connect(self.reject)
            bc.setStyleSheet("color: #94A3B8; background: transparent; border: 1px solid #475569; border-radius: 8px; padding: 8px 16px;")
            bb.addWidget(bc)
        bb.addStretch()
        bs = QPushButton("💾 保存"); bs.clicked.connect(self.accept)
        bs.setStyleSheet("background-color: #0EA5E9; color: white; border: none; border-radius: 8px; padding: 8px 24px; font-weight: bold;")
        bb.addWidget(bs); f.addLayout(bb)

    def upd_cp(self): 
        self.cp.setStyleSheet(f"background-color: {self.sel_color}; border-radius: 10px; border: 2px solid #E2E8F0;")
    
    def on_ps_col(self, i): 
        self.sel_color = ColorPalette.PRESET_COLORS[i][0]; self.upd_cp()
    
    def rnd_col(self): 
        self.sel_color = ColorPalette.get_random_color()
        self.bg.setExclusive(False); [b.setChecked(False) for b in self.bg.buttons()]; self.bg.setExclusive(True)
        self.upd_cp()
    
    def do_del(self): self.res_type = 'delete'; self.accept()
    def accept(self): 
        if not hasattr(self, 'res_type'): self.res_type='save'
        super().accept()
    def get_data(self):
        if len(self.date_list)==1 and hasattr(self, 'de'): self.date_list=[self.de.date().toPyDate()]
        return {"date_list": self.date_list, "content": self.ct.toPlainText(), "color": self.sel_color, "tags": self.tg.text(), "time": self.te.time().toString("HH:mm")}

# ==========================================
# 5. 日程视图
# ==========================================
class AgendaView(QWidget):
    back_signal = pyqtSignal(); data_changed_signal = pyqtSignal()
    def __init__(self):
        super().__init__(); self.current_date = date.today(); self.init_ui()
    def init_ui(self):
        l = QVBoxLayout(self); l.setContentsMargins(12,12,12,12); l.setSpacing(12)
        h = QHBoxLayout(); info = QVBoxLayout(); info.setSpacing(4)
        self.dl = QLabel(); self.dl.setStyleSheet("color: #F1F5F9; font-size: 24px; font-weight: bold; border:none;")
        self.ll = QLabel(); self.ll.setStyleSheet("color: #0EA5E9; font-size: 14px; border:none;")
        self.sl = QLabel(); self.sl.setStyleSheet("color: #64748B; font-size: 12px; border:none;")
        info.addWidget(self.dl); info.addWidget(self.ll); info.addWidget(self.sl); h.addLayout(info); h.addStretch()
        bb = QPushButton("← 返回"); bb.clicked.connect(self.back_signal.emit); bb.setCursor(Qt.CursorShape.PointingHandCursor)
        bb.setStyleSheet("color: #94A3B8; border: 1px solid #334155; border-radius: 8px; padding: 8px 16px; background: #1E293B;")
        h.addWidget(bb, alignment=Qt.AlignmentFlag.AlignTop); l.addLayout(h)

        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setStyleSheet("border:none; background:transparent;")
        self.lw = QWidget(); self.lw.setStyleSheet("background:transparent;")
        self.llyt = QVBoxLayout(self.lw); self.llyt.setAlignment(Qt.AlignmentFlag.AlignTop); self.llyt.setSpacing(10)
        sc.setWidget(self.lw); l.addWidget(sc)

        ab = QPushButton("➕ 添加新计划"); ab.setCursor(Qt.CursorShape.PointingHandCursor); ab.clicked.connect(lambda: self.opd(None))
        ab.setStyleSheet("background-color: #1E293B; border: 2px dashed #475569; border-radius: 12px; color: #94A3B8; padding: 14px; font-weight: bold;")
        l.addWidget(ab)

    def load_date(self, d):
        self.current_date = d; self.dl.setText(f"{d.year}年{d.month}月{d.day}日")
        lt = "农历"; 
        if ZhDate: 
            try: lt += " " + ZhDate.from_datetime(datetime(d.year, d.month, d.day)).chinese()
            except: pass
        self.ll.setText(lt)
        for i in reversed(range(self.llyt.count())): w=self.llyt.itemAt(i).widget(); w.setParent(None) if w else None
        
        plans = DATA_MGR.get_plans(str(d))
        uniq = []
        seen = set()
        for p in plans:
            if p['id'] not in seen:
                seen.add(p['id']); uniq.append(p)
        
        tot = len(uniq); done = sum(1 for p in uniq if p.get('completed',False))
        self.sl.setText(f"共 {tot} 个，完成 {done} 个") if tot else self.sl.setText("无计划")
        
        if not uniq:
            e = QLabel("📭 无计划"); e.setStyleSheet("color: #475569; padding: 40px; border:none;"); e.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.llyt.addWidget(e)
        else:
            for p in uniq:
                c = PlanCard(p, str(d)); c.clicked.connect(self.opd); c.completed_changed.connect(self.onc); self.llyt.addWidget(c)

    def onc(self): self.load_date(self.current_date); self.data_changed_signal.emit()
    def opd(self, pd):
        dr = pd.get('date_range', [str(self.current_date)]) if pd else [str(self.current_date)]
        dl = [datetime.strptime(x, "%Y-%m-%d").date() for x in dr]
        dlg = PlanDialog(self, dl, pd)
        if dlg.exec():
            if hasattr(dlg,'res_type') and dlg.res_type=='delete' and pd:
                DATA_MGR.delete_plan(str(self.current_date), pd['id'])
            else:
                d = dlg.get_data()
                if d['content'].strip():
                    if pd: DATA_MGR.update_plan(str(self.current_date), pd['id'], d['content'], d['color'], d['tags'], d['date_list'], d['time'])
                    else: DATA_MGR.add_plan(d['date_list'], d['content'], d['color'], d['tags'], d['time'])
            self.load_date(self.current_date); self.data_changed_signal.emit()

# ==========================================
# 6. 主窗口
# ==========================================
class MacCalendar(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.resize(460, 680); self.setStyleSheet("background: transparent;")
        self.today = date.today(); self.view_year = self.today.year; self.view_month = self.today.month
        self.selected_date = self.today; self.view_mode = 'day'; self.drag_pos = None
        self.multi_select_mode = False; self.selected_dates = set()
        self.day_cells = {}
        self.shift_start_date = None
        self.init_ui()
    

    def init_ui(self):
        ml = QVBoxLayout(); ml.setContentsMargins(10,10,10,10); self.setLayout(ml)
        wf = QWidget(); wf.setObjectName("MF"); wf.setStyleSheet("#MF { background-color: #0F172A; border-radius: 18px; border: 1px solid #334155; }"); ml.addWidget(wf)
        
        

        fl = QVBoxLayout(wf); fl.setContentsMargins(20,16,20,20); fl.setSpacing(12)




        tb = QHBoxLayout(); tb.setSpacing(10)
        self.tbtn = QPushButton(); self.tbtn.setCursor(Qt.CursorShape.PointingHandCursor); self.tbtn.clicked.connect(self.on_title_clicked)
        self.tbtn.setStyleSheet("QPushButton { background: transparent; color: #F1F5F9; font-size: 20px; font-weight: bold; border: none; text-align: left; padding: 4px; } QPushButton:hover { color: #38BDF8; }")
        tb.addWidget(self.tbtn)
        self.msl = QLabel(); self.msl.setStyleSheet("color: #A855F7; font-weight: bold; border:none;"); self.msl.hide(); tb.addWidget(self.msl); tb.addStretch()
        
        bl = QHBoxLayout(); bl.setSpacing(8)
        self.bm = self.cbtn("#FFBD2E","−",self.showMinimized); self.bx = self.cbtn("#28C93F","□",self.tm); self.bc = self.cbtn("#FF5F57","×",self.close)
        bl.addWidget(self.bm); bl.addWidget(self.bx); bl.addWidget(self.bc); tb.addLayout(bl); fl.addLayout(tb)

        self.stk = QStackedWidget(); fl.addWidget(self.stk)
        
        self.pg0 = QWidget(); cl = QVBoxLayout(self.pg0); cl.setContentsMargins(0,0,0,0); cl.setSpacing(10)
        self.nav_c = QWidget(); nl = QHBoxLayout(self.nav_c); nl.setContentsMargins(0,0,0,0)
        nl.addWidget(self.nbtn("◀", lambda: self.nav(-1)))
        
        self.td_btn = self.nbtn("今", self.go_today)
        self.td_btn.setStyleSheet("QPushButton { border: 1px solid #334155; border-radius: 8px; color: #F1F5F9; font-weight: bold; background: #1E293B; font-size: 14px; } QPushButton:hover { background-color: #334155; color: white; }")
        nl.addWidget(self.td_btn)
        
        ab = QPushButton("➕ 添加"); ab.setCursor(Qt.CursorShape.PointingHandCursor); ab.clicked.connect(self.add_from_cal)
        ab.setStyleSheet("QPushButton { background: #0EA5E9; color: white; border: none; border-radius: 6px; padding: 6px 12px; font-weight: bold; }"); nl.addWidget(ab)
        
        # --- AI 按钮 ---
        ai_btn = QPushButton("✨ AI"); 
        ai_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ai_btn.clicked.connect(self.open_chat)
        ai_btn.setStyleSheet("QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C3AED, stop:1 #DB2777); color: white; border: none; border-radius: 6px; padding: 6px 12px; font-weight: bold; }")
        nl.addWidget(ai_btn)
        
        nl.addStretch()
        nl.addWidget(self.nbtn("▶", lambda: self.nav(1))); cl.addWidget(self.nav_c)

        self.wh = QWidget(); whl = QHBoxLayout(self.wh); whl.setContentsMargins(0,8,0,8)
        for n in ["一","二","三","四","五","六","日"]: l=QLabel(n); l.setAlignment(Qt.AlignmentFlag.AlignCenter); l.setStyleSheet("color:#64748B;font-weight:bold;font-size:13px;border:none;"); whl.addWidget(l)
        cl.addWidget(self.wh)

        self.gl = QGridLayout(); self.gl.setSpacing(0); self.gl.setContentsMargins(0,0,0,0)
        cl.addLayout(self.gl); cl.addStretch(); self.stk.addWidget(self.pg0)

        self.ag = AgendaView(); self.ag.back_signal.connect(self.back); self.ag.data_changed_signal.connect(self.refresh)
        self.stk.addWidget(self.ag); self.refresh()


    def go_today(self):
        self.selected_date = self.today; self.view_year = self.today.year; self.view_month = self.today.month
        self.view_mode = 'day'; self.selected_dates.clear(); self.upd_ms(); self.refresh()

    def add_from_cal(self):
        dl = sorted(list(self.selected_dates)) if self.selected_dates else [self.selected_date]
        dlg = PlanDialog(self, dl, None)
        if dlg.exec() and hasattr(dlg, 'res_type') and dlg.res_type == 'save':
            d = dlg.get_data()
            if d['content'].strip():
                DATA_MGR.add_plan(d['date_list'], d['content'], d['color'], d['tags'], d['time'])
                self.selected_dates.clear(); self.refresh()
    
    def open_chat(self):
        """打开 AI 聊天窗口"""
        dlg = ChatDialog(self)
        dlg.plan_added.connect(self.refresh_all)
        dlg.exec()

    def refresh_all(self):
        """全面刷新"""
        self.refresh()
        if self.stk.currentIndex() == 1:
            self.ag.load_date(self.selected_date)

    def on_title_clicked(self):
        if self.stk.currentIndex()==0:
            self.view_mode = {'day':'month','month':'year','year':'day'}[self.view_mode]; self.refresh()
    def nav(self, o):
        if self.view_mode=='day':
            self.view_month += o
            if self.view_month>12: self.view_month=1; self.view_year+=1
            elif self.view_month<1: self.view_month=12; self.view_year-=1
        elif self.view_mode=='month': self.view_year+=o
        elif self.view_mode=='year': self.view_year+=o*10
        self.refresh()
    def sw_view(self, m, mo=None, y=None):
        if mo: self.view_month=mo
        if y: self.view_year=y
        self.view_mode=m; self.refresh()

    def refresh(self):
        for i in reversed(range(self.gl.count())): self.gl.itemAt(i).widget().setParent(None)
        self.day_cells.clear()
        if self.view_mode=='day': self.r_day()
        elif self.view_mode=='month': self.r_mon()
        elif self.view_mode=='year': self.r_year()
        self.upd_ms()

    def r_day(self):
        self.wh.show(); self.nav_c.show(); self.tbtn.setText(f"{self.view_year}年 {self.view_month}月")
        fw, nd = calendar.monthrange(self.view_year, self.view_month)
        p_y, p_m = (self.view_year-1, 12) if self.view_month==1 else (self.view_year, self.view_month-1)
        _, pd = calendar.monthrange(p_y, p_m)
        
        all_dates = []
        for i in range(fw): all_dates.append(date(p_y, p_m, pd-fw+i+1))
        for i in range(1, nd+1): all_dates.append(date(self.view_year, self.view_month, i))
        n_y, n_m = (self.view_year+1, 1) if self.view_month==12 else (self.view_year, self.view_month+1)
        grid_slots = 42; remain = grid_slots - len(all_dates)
        for i in range(1, remain+1): all_dates.append(date(n_y, n_m, i))

        self.layout_map = {}; occupied_tracks = {} 
        for d in all_dates:
            d_str = str(d); plans = DATA_MGR.get_plans(d_str); self.layout_map[d_str] = {}
            current_plan_ids = [p['id'] for p in plans]
            rows_to_free = []
            for row, pid in occupied_tracks.items():
                if pid not in current_plan_ids: rows_to_free.append(row)
            for r in rows_to_free: del occupied_tracks[r]
            
            for plan in plans:
                pid = plan['id']; assigned_row = -1
                for r, existing_pid in occupied_tracks.items():
                    if existing_pid == pid: assigned_row = r; break
                if assigned_row == -1:
                    row = 0
                    while True:
                        if row not in occupied_tracks: occupied_tracks[row] = pid; assigned_row = row; break
                        row += 1
                self.layout_map[d_str][pid] = assigned_row

        r, c = 0, 0
        for d in all_dates:
            is_cur = (d.month == self.view_month)
            cl = DayCell(d, is_cur, d==self.selected_date, self.layout_map.get(str(d), {}))
            cl.clicked.connect(lambda _, x=d: self.on_dc(x)); cl.doubleClicked.connect(self.go_ag)
            if d in self.selected_dates: cl.set_multi_selected(True)
            self.gl.addWidget(cl, r, c); self.day_cells[d]=cl
            c+=1; 
            if c>6: c=0; r+=1

    def on_dc(self, d):
        mods = QApplication.keyboardModifiers()
        if mods & Qt.KeyboardModifier.ShiftModifier:
            if not self.shift_start_date: self.shift_start_date = d
            for od in self.selected_dates:
                if od in self.day_cells: self.day_cells[od].set_multi_selected(False)
            self.selected_dates.clear()
            start = min(self.shift_start_date, d); end = max(self.shift_start_date, d)
            curr = start
            while curr <= end:
                self.selected_dates.add(curr); curr += timedelta(days=1)
            for dt in self.selected_dates:
                if dt in self.day_cells: self.day_cells[dt].set_multi_selected(True)
            self.upd_ms()
        else:
            for od in self.selected_dates:
                if od in self.day_cells: self.day_cells[od].set_multi_selected(False)
            self.selected_dates.clear(); self.upd_ms()
            self.selected_date = d; self.shift_start_date = d
            self.view_year=d.year; self.view_month=d.month; self.refresh()

    def upd_ms(self):
        if self.selected_dates: self.msl.setText(f"🎯 多选 ({len(self.selected_dates)})"); self.msl.show()
        else: self.msl.hide()

    def r_mon(self):
        self.wh.hide(); self.nav_c.show(); self.tbtn.setText(f"{self.view_year}年")
        for m in range(1, 13):
            sel = (m == self.view_month); cur = (self.view_year == self.today.year and m == self.today.month)
            b = GridBtn(f"{m}月", sel, cur); b.clicked.connect(lambda _, x=m: self.sw_view('day', mo=x))
            self.gl.addWidget(b, (m-1)//4, (m-1)%4)

    def r_year(self):
        self.wh.hide(); self.nav_c.show(); sy = (self.view_year // 10) * 10
        self.tbtn.setText(f"{sy} - {sy+9}"); dy = sy - 1
        for i in range(12):
            sel = (dy == self.view_year); cur = (dy == self.today.year)
            b = GridBtn(str(dy), sel, cur)
            if dy < sy or dy > sy+9: b.setStyleSheet("color: #475569;")
            b.clicked.connect(lambda _, x=dy: self.sw_view('month', y=x))
            self.gl.addWidget(b, i//4, i%4); dy += 1

    def go_ag(self, d): self.selected_date = d; self.ag.load_date(d); self.stk.setCurrentIndex(1)
    def back(self): self.stk.setCurrentIndex(0); self.refresh()
    def tm(self): self.showNormal() if self.isMaximized() else self.showMaximized()
    def cbtn(self, c, s, f):
        b = QPushButton(s); b.setFixedSize(14, 14); b.clicked.connect(f); b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(f"QPushButton {{ background-color: {c}; border-radius: 7px; border: none; color: transparent; font-weight: bold; font-size: 10px; }} QPushButton:hover {{ color: rgba(0, 0, 0, 0.6); }}")
        return b
    def nbtn(self, t, f):
        b = QPushButton(t); b.setFixedSize(32, 32); b.clicked.connect(f); b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet("QPushButton { border: 1px solid #334155; border-radius: 8px; color: #94A3B8; font-weight: bold; background: #1E293B; font-size: 14px; } QPushButton:hover { background-color: #334155; color: white; } QPushButton:pressed { background-color: #475569; }")
        return b
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton: self.drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft(); e.accept()
    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.MouseButton.LeftButton and self.drag_pos: self.move(e.globalPosition().toPoint() - self.drag_pos); e.accept()




if __name__ == '__main__':
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv); app.setStyle('Fusion'); win = MacCalendar(); win.show(); sys.exit(app.exec())