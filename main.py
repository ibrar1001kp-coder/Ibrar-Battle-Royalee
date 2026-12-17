from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle, Ellipse
from kivy.uix.widget import Widget
from random import randint

Window.clearcolor = (0.06, 0.09, 0.13, 1)

class GameData:
    coins = 1200
    character = "Soldier"
    vehicle = "Buggy"
    characters = ["Soldier"]
    vehicles = ["Buggy"]

data = GameData()

class Menu(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        layout = BoxLayout(orientation="vertical", padding=20, spacing=12)

        layout.add_widget(Label(
            text="[b]IBRAR BATTLE ROYALE[/b]",
            markup=True, font_size=27
        ))

        self.info = Label(text="")
        layout.add_widget(self.info)

        for title, action in [
            ("PLAY OFFLINE", self.play),
            ("CHARACTER SELECT", self.characters),
            ("VEHICLE GARAGE", self.garage),
            ("COIN SHOP", self.shop),
            ("ONLINE MODE - COMING SOON", self.online),
        ]:
            btn = Button(text=title, font_size=18)
            btn.bind(on_release=action)
            layout.add_widget(btn)

        self.add_widget(layout)
        Clock.schedule_interval(self.refresh, 1)

    def refresh(self, dt):
        self.info.text = f"Coins: {data.coins} | {data.character} | {data.vehicle}"

    def play(self, *args):
        self.manager.current = "arena"

    def characters(self, *args):
        self.manager.current = "characters"

    def garage(self, *args):
        self.manager.current = "garage"

    def shop(self, *args):
        self.manager.current = "shop"

    def online(self, *args):
        self.info.text = "Online multiplayer requires a game server."

class Store(Screen):
    store_type = ""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.layout = BoxLayout(
            orientation="vertical", padding=20, spacing=12
        )
        self.add_widget(self.layout)

    def show_items(self, items):
        self.layout.clear_widgets()
        self.layout.add_widget(Label(text=self.store_type, font_size=25))

        for name, price in items:
            btn = Button(
                text=f"{name} - {price} coins",
                font_size=18
            )
            btn.bind(on_release=lambda instance, n=name, p=price:
                     self.purchase(n, p))
            self.layout.add_widget(btn)

        back = Button(text="BACK TO MENU")
        back.bind(on_release=lambda x:
                  setattr(self.manager, "current", "menu"))
        self.layout.add_widget(back)

    def purchase(self, name, price):
        if self.store_type == "CHARACTER SELECT":
            owned = data.characters
            attribute = "character"
        else:
            owned = data.vehicles
            attribute = "vehicle"

        if name in owned:
            setattr(data, attribute, name)
        elif data.coins >= price:
            data.coins -= price
            owned.append(name)
            setattr(data, attribute, name)

        self.show_items(self.items)

class Characters(Store):
    store_type = "CHARACTER SELECT"
    items = [
        ("Soldier", 0),
        ("Ranger", 500),
        ("Desert Warrior", 900),
        ("Shadow", 1200)
    ]

    def on_enter(self):
        self.show_items(self.items)

class Garage(Store):
    store_type = "VEHICLE GARAGE"
    items = [
        ("Buggy", 0),
        ("Rally Car", 700),
        ("Armored SUV", 1200),
        ("Sports Car", 1800)
    ]

    def on_enter(self):
        self.show_items(self.items)

class Shop(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        layout = BoxLayout(orientation="vertical", padding=25, spacing=15)

        layout.add_widget(Label(text="COIN SHOP", font_size=28))
        layout.add_widget(Label(text="Daily reward: 300 coins"))

        reward = Button(text="COLLECT REWARD")
        reward.bind(on_release=self.reward)
        layout.add_widget(reward)

        back = Button(text="BACK")
        back.bind(on_release=lambda x:
                  setattr(self.manager, "current", "menu"))
        layout.add_widget(back)

        self.add_widget(layout)

    def reward(self, *args):
        data.coins += 300

class ArenaWidget(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.player_x = 0.5
        self.player_y = 0.45
        self.bots = [
            [randint(10, 90)/100, randint(20, 85)/100]
            for _ in range(6)
        ]
        self.bind(size=self.draw, pos=self.draw)
        Clock.schedule_interval(self.draw, 0.1)

    def move(self, dx, dy):
        self.player_x = max(0.05, min(0.95, self.player_x + dx))
        self.player_y = max(0.05, min(0.95, self.player_y + dy))
        self.draw()

    def draw(self, *args):
        self.canvas.clear()
        with self.canvas:
            Color(0.12, 0.35, 0.19)
            Rectangle(pos=self.pos, size=self.size)

            for x, y in self.bots:
                Color(0.9, 0.15, 0.12)
                Ellipse(
                    pos=(self.x+x*self.width-12,
                         self.y+y*self.height-12),
                    size=(24, 24)
                )

            Color(0.1, 0.5, 1)
            Ellipse(
                pos=(self.x+self.player_x*self.width-16,
                     self.y+self.player_y*self.height-16),
                size=(32, 32)
            )

class Arena(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical")

        self.field = ArenaWidget()
        root.add_widget(self.field)

        controls = BoxLayout(size_hint_y=0.2)

        for name, dx, dy in [
            ("LEFT", -0.04, 0),
            ("UP", 0, 0.04),
            ("DOWN", 0, -0.04),
            ("RIGHT", 0.04, 0)
        ]:
            btn = Button(text=name)
            btn.bind(on_release=lambda instance, x=dx, y=dy:
                     self.field.move(x, y))
            controls.add_widget(btn)

        root.add_widget(controls)

        back = Button(text="EXIT TO MENU", size_hint_y=0.12)
        back.bind(on_release=lambda x:
                  setattr(self.manager, "current", "menu"))
        root.add_widget(back)

        self.add_widget(root)

class BattleRoyaleApp(App):
    def build(self):
        manager = ScreenManager()
        manager.add_widget(Menu(name="menu"))
        manager.add_widget(Characters(name="characters"))
        manager.add_widget(Garage(name="garage"))
        manager.add_widget(Shop(name="shop"))
        manager.add_widget(Arena(name="arena"))
        return manager

if __name__ == "__main__":
    BattleRoyaleApp().run()

