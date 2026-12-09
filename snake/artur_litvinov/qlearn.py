"""Q-learning kodols, ko lieto train.py, live.py un report.py (turnīrs to neimportē)."""
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import snake_env  # noqa: E402
from snake_env import ACTIONS, REWARD_DEATH, SnakeEnv, is_deadly, map_names, next_cell  # noqa: E402
from agent import best_action, state_key  # noqa: E402

SEED = 42                  # visur: ε izvēlēm un nejaušajam aģentam
TRAIN_SEED_START = 1000    # treniņa spēļu sēklas: 1000, 1001, ... (turnīrs lieto 42–61)
EVAL_SEEDS = range(42, 62)  # tās pašas 20 spēles, ko turnīrā
OWN_MAP = HERE / "karte.txt"
OWN_MAP_NAME = "karte (sava)"


def all_maps():
    """Kopīgās kartes + sava karte."""
    return map_names() + [OWN_MAP_NAME]


def make_env(map_name, seed):
    """SnakeEnv kopīgajām kartēm un savai kartei (vidi nemainot)."""
    if map_name != OWN_MAP_NAME:
        return SnakeEnv(map_name, seed)
    old = snake_env.MAPS_DIR
    snake_env.MAPS_DIR = OWN_MAP.parent
    try:
        return SnakeEnv(OWN_MAP.stem, seed)
    finally:
        snake_env.MAPS_DIR = old


def death_reason(view, action):
    """Kāpēc čūska nomira, ja ar `action` spēle beidzās ar nāvi."""
    cell = next_cell(view, action)
    if is_deadly(view, cell):
        r, c = cell
        inside = 0 <= r < view.height and 0 <= c < view.width
        if inside and cell in view.snake[:-1]:
            return "ķermenis", cell
        return "siena", cell
    return "riņķošana", view.snake[0]


class QLearner:
    def __init__(self, mode="full", alpha=0.1, gamma=0.9, eps_start=0.1, eps_end=0.1,
                 eps_decay=1.0, shaping=False, seed=SEED):
        self.mode, self.alpha, self.gamma = mode, alpha, gamma
        self.eps_start, self.eps_end, self.eps_decay = eps_start, eps_end, eps_decay
        self.epsilon = eps_start
        self.shaping = shaping
        self.rng = random.Random(seed)
        self.q = {}
        self.games = 0

    def values(self, key):
        if key not in self.q:
            self.q[key] = [0.0, 0.0, 0.0]
        return self.q[key]

    def choose(self, key, explore=True):
        if explore and self.rng.random() < self.epsilon:
            return self.rng.choice(ACTIONS)
        return best_action(self.q.get(key, (0.0, 0.0, 0.0)))

    def update(self, key, action, reward, next_key, done):
        q = self.values(key)
        target = reward if done else reward + self.gamma * max(self.values(next_key))
        q[action] += self.alpha * (target - q[action])

    def end_game(self):
        self.games += 1
        self.epsilon = max(self.eps_end, self.eps_start * self.eps_decay ** self.games)

    def table(self):
        return {"mode": self.mode, "q": {k: [round(v, 4) for v in vals] for k, vals in sorted(self.q.items())}}


def _shaped(reward, view, new_view):
    """Treniņa atalgojums: +0,1 par tuvošanos ābolam, −0,1 par attālināšanos."""
    if reward != -0.01 or view.food is None:
        return reward
    (hr, hc), (nr, nc), (fr, fc) = view.snake[0], new_view.snake[0], view.food
    closer = abs(nr - fr) + abs(nc - fc) < abs(hr - fr) + abs(hc - fc)
    return reward + (0.1 if closer else -0.1)


def play_game(learner, map_name, seed, train=True, frames=None, max_steps=5000):
    """Viena spēle. Ja `train`, pēc katra soļa atjauno Q. Atgriež rezultātu vārdnīcu."""
    env = make_env(map_name, seed)
    view = env.view()
    key = state_key(view, learner.mode)
    reason, cell = "uzvara", None
    for _ in range(max_steps):
        if frames is not None:
            frames.append((view.snake, view.food))
        action = learner.choose(key, explore=train)
        new_view, reward, done = env.step(action)
        new_key = None if done else state_key(new_view, learner.mode)
        if train:
            r = _shaped(reward, view, new_view) if learner.shaping else reward
            learner.update(key, action, r, new_key, done)
        if done:
            if reward == REWARD_DEATH:
                reason, cell = death_reason(view, action)
            break
        view, key = new_view, new_key
    else:
        reason, cell = "laiks", view.snake[0]
    if frames is not None:
        frames.append((env.view().snake, env.view().food))
    if train:
        learner.end_game()
    return {"score": env.score, "reason": reason, "cell": cell}


def random_game(map_name, seed, rng):
    env = make_env(map_name, seed)
    view = env.view()
    for _ in range(5000):
        action = rng.choice(ACTIONS)
        new_view, reward, done = env.step(action)
        if done:
            reason, cell = death_reason(view, action) if reward == REWARD_DEATH else ("uzvara", None)
            return {"score": env.score, "reason": reason, "cell": cell}
        view = new_view
    return {"score": env.score, "reason": "laiks", "cell": view.snake[0]}
