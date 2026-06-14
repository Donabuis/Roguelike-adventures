#!/usr/bin/env python3
"""
Roguelike Adventures
====================
A complete, fully playable text-based roguelike RPG.

Explore procedurally generated dungeons, fight monsters, solve puzzles,
visit towns, trade, take on quests, level up your hero, and ultimately
defeat the Demon Lord to win the game.

Run with:  python3 roguelike_adventure.py
"""

import json
import os
import random

SAVE_FILE = "savegame.json"

# ---------------------------
# Global Configurations and Data
# ---------------------------
NUM_TOWNS = 50
SELECTED_TOWNS = 4

RACES = ["Human", "Elf", "Dwarf", "Orc", "Goblin", "Halfling", "Lizardfolk", "Half-Demon"]
CLASSES = ["Warrior", "Mage", "Rogue", "Spellblade", "Ranger", "Tinkerer"]

# Each race grants small stat bonuses so the choice matters.
RACE_BONUSES = {
    "Human":      {"hp": 10, "attack": 1, "defense": 1},
    "Elf":        {"hp": 0,  "attack": 2, "defense": 0},
    "Dwarf":      {"hp": 15, "attack": 0, "defense": 2},
    "Orc":        {"hp": 20, "attack": 3, "defense": 0},
    "Goblin":     {"hp": 0,  "attack": 1, "defense": 0},
    "Halfling":   {"hp": 5,  "attack": 0, "defense": 1},
    "Lizardfolk": {"hp": 10, "attack": 2, "defense": 1},
    "Half-Demon": {"hp": 10, "attack": 3, "defense": 1},
}

TOWN_QUALITIES = list(range(1, 11))
NPC_NAMES = ["Aldric", "Bryn", "Cedric", "Daria", "Elin", "Fiora", "Gareth", "Helena"]
MONSTER_FACTIONS = ["Undead", "Beast", "Demon", "Humanoid", "Elemental"]
RIDDLES = [
    {"question": "I speak without a mouth and hear without ears. I have nobody, but I come alive with wind. What am I?", "answer": "Echo"},
    {"question": "You measure my life in hours and I serve you by expiring. I'm quick when I'm thin and slow when I'm fat. What am I?", "answer": "Candle"},
    {"question": "I have cities, but no houses; forests, but no trees; and water, but no fish. What am I?", "answer": "Map"},
    {"question": "The more you take, the more you leave behind. What am I?", "answer": "Footsteps"},
    {"question": "What has keys but no locks, space but no room, and you can enter but not go in?", "answer": "Keyboard"},
]

# Item catalogue: name -> properties. Weapons add attack, armor adds defense,
# potions heal. Skill books are flavour items.
ITEMS = {
    "Dagger":          {"type": "weapon", "attack": 3,  "price": 70},
    "Bow":             {"type": "weapon", "attack": 5,  "price": 80},
    "Axe":             {"type": "weapon", "attack": 7,  "price": 90},
    "Sword":           {"type": "weapon", "attack": 8,  "price": 100},
    "Wand":            {"type": "weapon", "attack": 9,  "price": 130},
    "Leather Armor":   {"type": "armor",  "defense": 2, "price": 60},
    "Helmet":          {"type": "armor",  "defense": 3, "price": 70},
    "Shield":          {"type": "armor",  "defense": 4, "price": 80},
    "Chainmail":       {"type": "armor",  "defense": 6, "price": 120},
    "Enchanted Amulet":{"type": "armor",  "defense": 8, "price": 200},
    "Health Potion":   {"type": "potion", "heal": 50,   "price": 40},
    "Greater Potion":  {"type": "potion", "heal": 100,  "price": 75},
    "Rope":            {"type": "misc",   "price": 20},
    "Torch":           {"type": "misc",   "price": 15},
    "Map":             {"type": "misc",   "price": 30},
    "Spell Book":      {"type": "book",   "price": 150},
}


# ---------------------------
# Input helpers (never crash on bad input)
# ---------------------------
def prompt(message):
    """Read a line of input, treating EOF as a graceful quit."""
    try:
        return input(message)
    except EOFError:
        print("\nNo more input. Exiting.")
        raise SystemExit(0)


def prompt_int(message, low, high):
    """Prompt until the user enters an integer within [low, high]."""
    while True:
        raw = prompt(message).strip()
        if raw.lstrip("-").isdigit():
            value = int(raw)
            if low <= value <= high:
                return value
        print(f"Please enter a number between {low} and {high}.")


def prompt_choice(message, options):
    """Show a numbered menu and return the index of the chosen option."""
    for idx, label in enumerate(options):
        print(f"{idx + 1}. {label}")
    return prompt_int(message, 1, len(options)) - 1


# ---------------------------
# Player and Combat System
# ---------------------------
class Player:
    def __init__(self, name, race, pclass):
        self.name = name
        self.race = race
        self.pclass = pclass
        self.level = 1
        bonus = RACE_BONUSES.get(race, {})
        self.max_hp = 100 + bonus.get("hp", 0)
        self.hp = self.max_hp
        self.base_attack = bonus.get("attack", 0)
        self.base_defense = bonus.get("defense", 0)
        self.inventory = []          # list of item name strings
        self.equipped_weapon = None
        self.equipped_armor = None
        self.currency = 50
        self.experience = 0
        self.skill_points = 0
        self.skills = self.init_skills()
        self.reputation = {}
        # Quest progress tracking
        self.monsters_slain = 0
        self.bosses_slain = 0
        self.puzzles_solved = 0
        self.artifact_found = False

    def init_skills(self):
        base_skills = {
            "Warrior":   {"Power Strike": 1},
            "Mage":      {"Fireball": 1},
            "Rogue":     {"Stealth Attack": 1},
            "Spellblade":{"Arcane Slash": 1},
            "Ranger":    {"Precision Shot": 1},
            "Tinkerer":  {"Gadget Blast": 1},
        }
        return base_skills.get(self.pclass, {"Strike": 1})

    @property
    def attack_bonus(self):
        bonus = self.base_attack
        if self.equipped_weapon:
            bonus += ITEMS[self.equipped_weapon].get("attack", 0)
        return bonus

    @property
    def defense_bonus(self):
        bonus = self.base_defense
        if self.equipped_armor:
            bonus += ITEMS[self.equipped_armor].get("defense", 0)
        return bonus

    def gain_experience(self, amount):
        self.experience += amount
        print(f"You gain {amount} XP.")
        while self.experience >= self.level * 50:
            self.experience -= self.level * 50
            self.level_up()

    def level_up(self):
        self.level += 1
        bonus_hp = random.randint(10, 20)
        self.max_hp += bonus_hp
        self.hp = self.max_hp
        self.skill_points += 1
        print(f"*** {self.name} reached level {self.level}! Max HP +{bonus_hp}. "
              f"Skill points available: {self.skill_points} ***")

    def use_special(self, monster):
        skill_name = list(self.skills.keys())[0]
        base_power = self.skills[skill_name]
        damage = random.randint(15, 25) + base_power * 5 + self.level * 2 + self.attack_bonus
        print(f"{self.name} uses {skill_name}, dealing {damage} damage!")
        monster.hp -= damage

    def upgrade_skill(self):
        if self.skill_points <= 0:
            print("No skill points available to upgrade.")
            return
        names = list(self.skills.keys())
        print("\nChoose a skill to upgrade:")
        idx = prompt_choice("Skill number: ",
                            [f"{n} (lvl {self.skills[n]})" for n in names])
        chosen = names[idx]
        self.skills[chosen] += 1
        self.skill_points -= 1
        print(f"{chosen} upgraded to level {self.skills[chosen]}!")

    def equip(self, item):
        info = ITEMS.get(item, {})
        if info.get("type") == "weapon":
            self.equipped_weapon = item
            print(f"You equip the {item}. (+{info['attack']} attack)")
        elif info.get("type") == "armor":
            self.equipped_armor = item
            print(f"You equip the {item}. (+{info['defense']} defense)")
        else:
            print(f"You can't equip the {item}.")

    def use_potion(self):
        potions = [i for i in self.inventory if ITEMS.get(i, {}).get("type") == "potion"]
        if not potions:
            print("You have no potions.")
            return False
        names = list(dict.fromkeys(potions))  # unique, preserve order
        print("\nChoose a potion to drink:")
        idx = prompt_choice("Potion number: ",
                            [f"{n} (heal {ITEMS[n]['heal']}) x{potions.count(n)}" for n in names])
        chosen = names[idx]
        heal = ITEMS[chosen]["heal"]
        self.inventory.remove(chosen)
        before = self.hp
        self.hp = min(self.max_hp, self.hp + heal)
        print(f"You drink a {chosen} and recover {self.hp - before} HP. (HP: {self.hp}/{self.max_hp})")
        return True

    def manage_inventory(self):
        if not self.inventory:
            print("\nYour inventory is empty.")
            return
        while True:
            print("\n=== Inventory ===")
            counts = {}
            for item in self.inventory:
                counts[item] = counts.get(item, 0) + 1
            unique = list(counts.keys())
            for idx, item in enumerate(unique):
                info = ITEMS.get(item, {})
                print(f"{idx + 1}. {item} x{counts[item]} ({info.get('type', 'item')})")
            print("0. Back")
            print(f"Equipped weapon: {self.equipped_weapon or 'None'} (+{self.attack_bonus} atk) | "
                  f"Equipped armor: {self.equipped_armor or 'None'} (+{self.defense_bonus} def)")
            sel = prompt_int("Select an item to equip/use (0 to go back): ", 0, len(unique))
            if sel == 0:
                return
            item = unique[sel - 1]
            info = ITEMS.get(item, {})
            if info.get("type") in ("weapon", "armor"):
                self.equip(item)
            elif info.get("type") == "potion":
                self.use_potion()
            elif info.get("type") == "book":
                print("You study the tome but already know your craft well.")
            else:
                print(f"The {item} isn't something you can use right now.")

    def show_status(self):
        print(f"\n=== {self.name}'s Status ===")
        print(f"Race: {self.race} | Class: {self.pclass} | Level: {self.level}")
        print(f"HP: {self.hp}/{self.max_hp} | Currency: {self.currency} | "
              f"XP: {self.experience}/{self.level * 50}")
        print(f"Attack bonus: +{self.attack_bonus} | Defense bonus: +{self.defense_bonus}")
        print(f"Weapon: {self.equipped_weapon or 'None'} | Armor: {self.equipped_armor or 'None'}")
        print("Inventory:", ", ".join(self.inventory) if self.inventory else "Empty")
        print("Skills:", ", ".join(f"{k} (lvl {v})" for k, v in self.skills.items()))
        print(f"Skill points: {self.skill_points}")
        print(f"Monsters slain: {self.monsters_slain} | Bosses slain: {self.bosses_slain} | "
              f"Puzzles solved: {self.puzzles_solved} | Sunstone: "
              f"{'Yes' if self.artifact_found else 'No'}")
        if self.reputation:
            print("Reputation:", ", ".join(f"{f}: {r}" for f, r in self.reputation.items()))
        print("=========================\n")

    # ---- Save / Load ----
    def to_dict(self):
        return {
            "name": self.name, "race": self.race, "pclass": self.pclass,
            "level": self.level, "max_hp": self.max_hp, "hp": self.hp,
            "base_attack": self.base_attack, "base_defense": self.base_defense,
            "inventory": self.inventory, "equipped_weapon": self.equipped_weapon,
            "equipped_armor": self.equipped_armor, "currency": self.currency,
            "experience": self.experience, "skill_points": self.skill_points,
            "skills": self.skills, "reputation": self.reputation,
            "monsters_slain": self.monsters_slain, "bosses_slain": self.bosses_slain,
            "puzzles_solved": self.puzzles_solved, "artifact_found": self.artifact_found,
        }

    @classmethod
    def from_dict(cls, data):
        p = cls(data["name"], data["race"], data["pclass"])
        for key, value in data.items():
            setattr(p, key, value)
        return p


class Monster:
    def __init__(self, name, level, monster_type="Normal", is_boss=False):
        self.name = name
        self.level = level
        self.is_boss = is_boss
        self.monster_type = monster_type
        self.faction = random.choice(MONSTER_FACTIONS)
        self.hp = 20 + level * 10
        self.attack = 5 + level * 3
        self.defense = random.randint(1, 5) + level
        if is_boss:
            self.hp *= 2
            self.attack = int(self.attack * 1.5)
        self.max_hp = self.hp

    def __str__(self):
        return f"{self.name} (Lvl {self.level}, {self.faction}) - HP: {self.hp}/{self.max_hp}"


def combat(player, monster):
    print(f"\n--- Combat! {player.name} vs {monster.name} ---")
    print(monster)
    while player.hp > 0 and monster.hp > 0:
        print(f"\n{player.name}: {player.hp}/{player.max_hp} HP   |   "
              f"{monster.name}: {max(0, monster.hp)}/{monster.max_hp} HP")
        idx = prompt_choice("Choose an action:\n",
                            ["Attack", "Defend", "Special", "Use Potion", "Run"])
        defending = False

        if idx == 0:  # Attack
            raw = random.randint(10, 20) + player.level + player.attack_bonus
            damage = max(1, raw - monster.defense // 2)
            monster.hp -= damage
            print(f"You strike for {damage} damage!")
        elif idx == 1:  # Defend
            defending = True
            print("You brace yourself, halving the next incoming hit.")
        elif idx == 2:  # Special
            player.use_special(monster)
        elif idx == 3:  # Use Potion
            if not player.use_potion():
                continue  # no potion used -> don't waste the turn
        elif idx == 4:  # Run
            chance = 0.25 if monster.is_boss else 0.5
            if random.random() < chance:
                print("You successfully escaped the battle!")
                return "fled"
            print("Escape failed!")

        # Monster's turn (if still alive)
        if monster.hp > 0:
            m_damage = random.randint(monster.attack // 2, monster.attack)
            m_damage = max(1, m_damage - player.defense_bonus)
            if defending:
                m_damage = max(0, m_damage // 2)
            player.hp -= m_damage
            print(f"{monster.name} hits you for {m_damage} damage!")

        if player.hp <= 0:
            print("\nYou have been defeated...")
            return "defeat"

    # Victory
    reward = monster.level * 20 + (50 if monster.is_boss else 0)
    print(f"\nYou defeated {monster.name}! Reward: {reward} currency.")
    player.currency += reward
    player.monsters_slain += 1
    if monster.is_boss:
        player.bosses_slain += 1
    player.gain_experience(monster.level * 10 + (30 if monster.is_boss else 0))
    return "victory"


def generate_monster(dungeon_depth):
    adjectives = ["Ferocious", "Cunning", "Savage", "Mighty", "Ancient"]
    monster_types = ["Goblin", "Skeleton", "Orc", "Giant Spider", "Zombie",
                     "Bat", "Slime", "Imp", "Wraith"]
    name = f"{random.choice(adjectives)} {random.choice(monster_types)}"
    level = random.randint(max(1, dungeon_depth - 2), dungeon_depth)
    chance = random.random()
    if chance < 0.1:
        return Monster(f"Boss {name}", level, "Boss", is_boss=True)
    if chance < 0.3:
        return Monster(f"Elite {name}", level, "Elite")
    return Monster(name, level, "Normal")


# ---------------------------
# Puzzle System
# ---------------------------
class Puzzle:
    def __init__(self, question, answer, reward):
        self.question = question
        self.answer = answer
        self.reward = reward

    def attempt(self):
        print("\nPuzzle: " + self.question)
        user_answer = prompt("Your answer: ").strip().lower()
        if user_answer == self.answer.lower():
            print("Correct!")
            return True
        print(f"Incorrect! The answer was '{self.answer}'.")
        return False

    @staticmethod
    def generate_random_puzzle():
        if random.random() < 0.5:
            a, b = random.randint(1, 20), random.randint(1, 20)
            return Puzzle(f"What is {a} + {b}?", str(a + b), random.randint(20, 40))
        riddle = random.choice(RIDDLES)
        return Puzzle(riddle["question"], riddle["answer"], random.randint(30, 50))


# ---------------------------
# Dungeon Generation
# ---------------------------
class Room:
    def __init__(self, room_type):
        self.room_type = room_type
        self.content = None
        self.description = ""

    def generate_content(self, dungeon_depth):
        if self.room_type == "monster":
            self.content = generate_monster(dungeon_depth)
            self.description = f"You encounter a {self.content.name} lurking in the shadows."
        elif self.room_type == "puzzle":
            self.content = Puzzle.generate_random_puzzle()
            self.description = "An ancient inscription puzzles you."
        elif self.room_type == "treasure":
            self.content = random.randint(20, 100)
            self.description = "A mysterious treasure chest glimmers in the dim light."
        elif self.room_type == "trap":
            self.content = random.randint(10, 30)
            self.description = "A hidden trap is triggered!"
        elif self.room_type == "rest":
            self.content = random.randint(20, 40)
            self.description = "A serene chamber offers a moment of rest."
        elif self.room_type == "mystery":
            self.content = random.choice(["blessing", "curse", "artifact"])
            self.description = "A mysterious aura fills the room..."
        else:
            self.description = "The room is strangely quiet and empty."


class Dungeon:
    def __init__(self, depth):
        self.depth = depth
        self.rooms = []
        self.generate_dungeon()

    def generate_dungeon(self):
        room_types = ["monster", "puzzle", "treasure", "trap", "empty", "rest", "mystery"]
        weights = [30, 15, 15, 10, 10, 10, 10]
        for _ in range(self.depth):
            r_type = random.choices(room_types, weights=weights, k=1)[0]
            room = Room(r_type)
            room.generate_content(self.depth)
            self.rooms.append(room)

    def explore(self, player):
        print(f"\n=== Entering a dungeon with {self.depth} rooms ===")
        for index, room in enumerate(self.rooms):
            print(f"\nRoom {index + 1}/{self.depth}: {room.description}")

            if room.room_type == "monster":
                result = combat(player, room.content)
                if result == "defeat":
                    return False
                if result == "fled":
                    print("You retreat from the dungeon to safety.")
                    return True
            elif room.room_type == "puzzle":
                if room.content.attempt():
                    reward = room.content.reward
                    print(f"You solved the puzzle and earn {reward} currency!")
                    player.currency += reward
                    player.puzzles_solved += 1
                else:
                    penalty = random.randint(10, 20)
                    print(f"You lose {penalty} HP!")
                    player.hp -= penalty
            elif room.room_type == "treasure":
                print(f"You collect {room.content} currency from the treasure chest!")
                player.currency += room.content
                if random.random() < 0.3:
                    loot = random.choice([i for i, v in ITEMS.items()
                                          if v.get("type") in ("weapon", "armor", "potion")])
                    player.inventory.append(loot)
                    print(f"You also find a {loot}!")
            elif room.room_type == "trap":
                print(f"A trap deals {room.content} damage to you!")
                player.hp -= room.content
            elif room.room_type == "rest":
                heal = room.content
                before = player.hp
                player.hp = min(player.max_hp, player.hp + heal)
                print(f"You rest and recover {player.hp - before} HP!")
            elif room.room_type == "mystery":
                self.resolve_mystery(player, room)

            if player.hp <= 0:
                print("Your wounds prove fatal...")
                return False

        print("\nYou have successfully cleared the dungeon!")
        return True

    def resolve_mystery(self, player, room):
        if room.content == "blessing":
            bonus = random.randint(10, 30)
            player.hp = min(player.max_hp, player.hp + bonus)
            print(f"A blessing restores {bonus} HP!")
        elif room.content == "curse":
            damage = random.randint(10, 25)
            player.hp -= damage
            print(f"A curse deals {damage} damage!")
        else:  # artifact
            if not player.artifact_found:
                player.artifact_found = True
                print("You discover the fabled Sunstone Artifact! Its power will aid you "
                      "against the Demon Lord.")
            else:
                bonus = random.randint(30, 60)
                player.currency += bonus
                print(f"You find a glittering relic worth {bonus} currency!")


# ---------------------------
# Town, Shop, NPC, and Quest Systems
# ---------------------------
class Shop:
    def __init__(self, shop_type):
        self.shop_type = shop_type
        self.inventory = self.generate_inventory()

    def generate_inventory(self):
        by_type = {
            "Weapon": ["Sword", "Axe", "Dagger", "Bow", "Wand"],
            "Armor": ["Shield", "Helmet", "Chainmail", "Leather Armor", "Enchanted Amulet"],
            "Potion": ["Health Potion", "Greater Potion"],
            "General Goods": ["Rope", "Torch", "Map"],
            "Magic": ["Spell Book", "Wand", "Enchanted Amulet"],
        }
        available = by_type.get(self.shop_type, [])
        return random.sample(available, k=min(3, len(available)))

    def enter(self, player):
        print(f"\nWelcome to the {self.shop_type} Shop!")
        while True:
            print(f"\nYour currency: {player.currency}")
            print("Shop Inventory:")
            for idx, item in enumerate(self.inventory):
                price = ITEMS[item]["price"]
                print(f"{idx + 1}. {item} - {price} currency")
            print("0. Exit Shop")
            choice = prompt_int("Select an item to buy (0 to exit): ", 0, len(self.inventory))
            if choice == 0:
                break
            item = self.inventory[choice - 1]
            price = ITEMS[item]["price"]
            if player.currency >= price:
                player.currency -= price
                player.inventory.append(item)
                print(f"You bought {item}!")
                if ITEMS[item]["type"] in ("weapon", "armor"):
                    ans = prompt("Equip it now? (yes/no): ").strip().lower()
                    if ans in ("y", "yes"):
                        player.equip(item)
            else:
                print("Not enough currency to purchase that item.")


class NPC:
    def __init__(self, name):
        self.name = name
        self.dialogue = random.choice([
            "The winds whisper secrets to those who listen.",
            "Beware the dangers lurking in the dungeons.",
            "Fortune favors the bold, traveler.",
            "Sometimes, the smallest treasure holds the greatest value.",
            "They say the Demon Lord can only be slain by one who carries the Sunstone.",
        ])

    def speak(self):
        print(f"{self.name} says: '{self.dialogue}'")


class Quest:
    """A goal-tracked quest that completes only when its condition is met."""
    TEMPLATES = [
        ("Slay 3 monsters in the dungeons.", "monsters", 3),
        ("Defeat a boss monster.", "bosses", 1),
        ("Solve 2 puzzles.", "puzzles", 2),
        ("Amass 250 currency.", "currency", 250),
    ]

    def __init__(self):
        desc, metric, target = random.choice(self.TEMPLATES)
        self.description = desc
        self.metric = metric
        self.target = target
        self.baseline = None
        self.completed = False
        self.reward = random.randint(50, 150)

    def _current(self, player):
        return {
            "monsters": player.monsters_slain,
            "bosses": player.bosses_slain,
            "puzzles": player.puzzles_solved,
            "currency": player.currency,
        }[self.metric]

    def accept(self, player):
        if self.baseline is None:
            self.baseline = 0 if self.metric == "currency" else self._current(player)
        print(f"Quest accepted: {self.description} (Reward: {self.reward} currency)")

    def check_completion(self, player):
        if self.completed:
            print("You have already completed this quest.")
            return
        if self.baseline is None:
            self.accept(player)
            return
        progress = self._current(player) - self.baseline
        if progress >= self.target:
            self.completed = True
            player.currency += self.reward
            print(f"Quest complete! '{self.description}' "
                  f"You earn {self.reward} currency.")
        else:
            print(f"Quest progress: {max(0, progress)}/{self.target}. Keep going!")


class Town:
    def __init__(self, name, quality):
        self.name = name
        self.quality = quality
        self.shops = []
        self.npcs = []
        self.quest = None
        self.generate_town_features()

    def generate_town_features(self):
        shop_types = ["Weapon", "Armor", "Potion", "General Goods", "Magic"]
        for _ in range(random.randint(1, 4)):
            self.shops.append(Shop(random.choice(shop_types)))
        for _ in range(random.randint(1, 3)):
            self.npcs.append(NPC(random.choice(NPC_NAMES)))
        if random.random() < 0.6:
            self.quest = Quest()

    def visit(self, player):
        print(f"\n=== Welcome to {self.name} (Quality: {self.quality}) ===")
        while True:
            print("\nTown Menu:")
            idx = prompt_choice("Choose an option:\n",
                                ["Visit a Shop", "Talk to NPCs", "Explore the Town",
                                 "Quest Board", "Rest at the Inn (20 currency)", "Leave Town"])
            if idx == 0:
                self.visit_shop(player)
            elif idx == 1:
                self.talk_npcs()
            elif idx == 2:
                self.explore_town(player)
            elif idx == 3:
                self.handle_quest(player)
            elif idx == 4:
                self.rest_at_inn(player)
            elif idx == 5:
                print(f"Leaving {self.name}...")
                break

    def visit_shop(self, player):
        if not self.shops:
            print("There are no shops in this town.")
            return
        print("\nAvailable Shops:")
        idx = prompt_choice("Select a shop: ",
                            [f"{s.shop_type} Shop" for s in self.shops])
        self.shops[idx].enter(player)

    def talk_npcs(self):
        if not self.npcs:
            print("There is no one to talk to here.")
            return
        for npc in self.npcs:
            npc.speak()

    def rest_at_inn(self, player):
        if player.currency < 20:
            print("You can't afford a room (20 currency).")
            return
        player.currency -= 20
        player.hp = player.max_hp
        print("You rest at the inn and fully recover your HP!")

    def explore_town(self, player):
        event = random.choice(["festival", "market crash", "bandit attack",
                               "calm day", "mysterious traveler"])
        if event == "festival":
            bonus = random.randint(20, 50)
            player.currency += bonus
            print(f"A lively festival is underway! You earn {bonus} currency from tips.")
        elif event == "market crash":
            loss = random.randint(10, 30)
            player.currency = max(0, player.currency - loss)
            print(f"A sudden market crash costs you {loss} currency.")
        elif event == "bandit attack":
            damage = random.randint(15, 30)
            player.hp = max(1, player.hp - damage)  # towns never kill you outright
            print(f"Bandits raid the town! You take {damage} damage while escaping.")
        elif event == "mysterious traveler":
            print("A mysterious traveler hints at treasures hidden deep in the dungeons.")
        else:
            print("The town seems peaceful and uneventful.")

    def handle_quest(self, player):
        if not self.quest:
            print("No quests available in this town.")
            return
        print(f"\nQuest Board: {self.quest.description} "
              f"(Reward: {self.quest.reward} currency)")
        if self.quest.completed:
            print("You've already completed this quest. Thank you, hero!")
            return
        if self.quest.baseline is None:
            ans = prompt("Accept this quest? (yes/no): ").strip().lower()
            if ans in ("y", "yes"):
                self.quest.accept(player)
            else:
                print("Maybe later.")
        else:
            self.quest.check_completion(player)


def generate_towns():
    towns = []
    for i in range(1, NUM_TOWNS + 1):
        towns.append(Town(f"Town {i}", random.choice(TOWN_QUALITIES)))
    return towns


def select_towns(towns):
    return random.sample(towns, k=SELECTED_TOWNS)


# ---------------------------
# World, Faction, and Region Systems
# ---------------------------
class Faction:
    def __init__(self, name, description, alignment):
        self.name = name
        self.description = description
        self.alignment = alignment


class Region:
    def __init__(self, name, lore, factions):
        self.name = name
        self.lore = lore
        self.factions = factions

    def introduce(self):
        print(f"\nWelcome to the region of {self.name}.")
        print(self.lore)
        print("Factions present here:")
        for faction in self.factions:
            print(f"- {faction.name}: {faction.description}")


class World:
    def __init__(self):
        self.regions = []
        self.generate_world()

    def generate_world(self):
        f1 = Faction("The White Council", "A noble assembly devoted to ancient wisdom and magic.", "good")
        f2 = Faction("The Iron Legion", "A brutal military order seeking conquest.", "evil")
        f3 = Faction("The Shadow Guild", "A secretive organization dealing in espionage and trade.", "neutral")
        self.regions.append(Region("Eldoria",
            "A land of ancient forests, enchanted ruins, and whispered legends.", [f1, f3]))
        self.regions.append(Region("Drakmoor",
            "A harsh, volcanic realm ruled by warlords and scorched by conflict.", [f2]))

    def travel(self, player):
        print("\n=== World Travel ===")
        idx = prompt_choice("Select a region to travel to: ",
                            [r.name for r in self.regions] + ["Stay where you are"])
        if idx < len(self.regions):
            self.regions[idx].introduce()
            reward = random.randint(20, 60)
            player.currency += reward
            print(f"You trade with the locals and earn {reward} currency.")


# ---------------------------
# Final Boss / Win Condition
# ---------------------------
def final_battle(player):
    print("\n" + "=" * 50)
    print("THE FINAL BATTLE: The Demon Lord Malakar awakens!")
    print("=" * 50)
    if player.level < 5:
        print("Malakar's power is overwhelming. You sense you are not yet ready "
              "(reach at least level 5 first).")
        return False
    boss = Monster("Demon Lord Malakar", player.level + 3, "Final Boss", is_boss=True)
    boss.hp = int(boss.hp * 1.5)
    boss.max_hp = boss.hp
    if player.artifact_found:
        print("The Sunstone Artifact blazes with light, weakening Malakar!")
        boss.hp = int(boss.hp * 0.7)
        boss.max_hp = boss.hp
        boss.attack = int(boss.attack * 0.8)
    result = combat(player, boss)
    if result == "victory":
        print("\n" + "*" * 50)
        print("You have slain the Demon Lord and saved the realm!")
        print("CONGRATULATIONS -- YOU HAVE WON ROGUELIKE ADVENTURES!")
        print("*" * 50)
        return True
    if result == "defeat":
        print("The realm falls into darkness... Game Over.")
    else:
        print("You flee from Malakar. The realm still needs a hero.")
    return False


# ---------------------------
# Save / Load
# ---------------------------
def save_game(player):
    try:
        with open(SAVE_FILE, "w", encoding="utf-8") as fh:
            json.dump(player.to_dict(), fh, indent=2)
        print(f"Game saved to {SAVE_FILE}.")
    except OSError as exc:
        print(f"Could not save game: {exc}")


def load_game():
    if not os.path.exists(SAVE_FILE):
        return None
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return Player.from_dict(data)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Could not load save file: {exc}")
        return None


# ---------------------------
# Character Creation
# ---------------------------
def create_character():
    print("\n--- Character Creation ---")
    name = prompt("Enter your character's name: ").strip() or "Adventurer"

    print("\nChoose your race:")
    race = RACES[prompt_choice("Race number: ", RACES)]
    print("\nChoose your class:")
    pclass = CLASSES[prompt_choice("Class number: ", CLASSES)]

    player = Player(name, race, pclass)
    player.inventory.append("Health Potion")  # starting gear
    print(f"\nWelcome, {player.name} the {player.race} {player.pclass}!")
    print("You begin your journey with a Health Potion in your pack.")
    return player


# ---------------------------
# Main Game Loop
# ---------------------------
def main():
    print("=" * 50)
    print("        ROGUELIKE ADVENTURES")
    print("=" * 50)
    print("Defeat the Demon Lord Malakar to save the realm!")
    print("Tip: reach level 5 and find the Sunstone Artifact first.")

    player = None
    if os.path.exists(SAVE_FILE):
        ans = prompt("\nA saved game was found. Load it? (yes/no): ").strip().lower()
        if ans in ("y", "yes"):
            player = load_game()
            if player:
                print(f"Welcome back, {player.name}!")
    if player is None:
        player = create_character()

    available_towns = select_towns(generate_towns())
    world = World()

    while True:
        print("\n=== Main Menu ===")
        idx = prompt_choice("Choose an option:\n", [
            "Enter a Dungeon",
            "Visit a Town",
            "Manage Inventory",
            "Upgrade Skill",
            "Show Status",
            "Travel the World",
            "Challenge the Demon Lord (final battle)",
            "Save Game",
            "Quit",
        ])

        if idx == 0:
            dungeon = Dungeon(random.randint(5, 10))
            if not dungeon.explore(player):
                print("\nGame Over!")
                ans = prompt("Load your last save? (yes/no): ").strip().lower()
                if ans in ("y", "yes"):
                    loaded = load_game()
                    if loaded:
                        player = loaded
                        print(f"Welcome back, {player.name}!")
                        continue
                break
        elif idx == 1:
            print("\nAvailable Towns:")
            t = prompt_choice("Select a town to visit: ",
                              [f"{t.name} (Quality: {t.quality})" for t in available_towns]
                              + ["Cancel"])
            if t < len(available_towns):
                available_towns[t].visit(player)
        elif idx == 2:
            player.manage_inventory()
        elif idx == 3:
            player.upgrade_skill()
        elif idx == 4:
            player.show_status()
        elif idx == 5:
            world.travel(player)
        elif idx == 6:
            if final_battle(player):
                break  # player won
            if player.hp <= 0:
                break  # player died
        elif idx == 7:
            save_game(player)
        elif idx == 8:
            ans = prompt("Save before quitting? (yes/no): ").strip().lower()
            if ans in ("y", "yes"):
                save_game(player)
            print("Thanks for playing! Farewell, brave adventurer!")
            break


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, SystemExit):
        print("\nUntil next time, adventurer!")
