from .catalog import MAX_BUDGET


PROJECT_STRATEGIES = (
    ("Базовый пакет", "Расширенный пакет"),
    ("Согласовать объём", "Запросить правки"),
)
ACTIONS = ("Сотрудничать", "Отказаться")
BEHAVIORS = ("Всегда сотрудничать", "Всегда отказываться", "Повторять ход соперника")
DEFAULT_PD = {"T": 5, "R": 3, "P": 1, "S": 0}
MAX_BONUS = 1_000_000
MAX_ROUNDS = 1000


def validate_game_data(data, project=True):
    if project:
        if (
            not isinstance(data.get("budget"), int)
            or not 1 <= data["budget"] <= MAX_BUDGET
        ):
            raise ValueError("Укажите бюджет от 1 до 50 000 000 ₸.")
        if (
            not isinstance(data.get("bonus"), int)
            or not 0 <= data["bonus"] <= MAX_BONUS
        ):
            raise ValueError("Бонус студии должен быть от 0 до 1 000 000 ₸.")
        return

    values = [data.get(key) for key in ("T", "R", "P", "S")]
    if any(
        not isinstance(value, int) or not -1000 <= value <= 1000 for value in values
    ):
        raise ValueError("Введите целые выигрыши от −1000 до 1000.")
    t, r, p, s = values
    if not t > r > p > s:
        raise ValueError("Для дилеммы требуется T > R > P > S.")


def create_players(project):
    return ("Дизайн-студия RELOAD", project["client"])


def calculate_payoff(a, b, data):
    validate_game_data(data)
    if a not in (0, 1) or b not in (0, 1):
        raise ValueError("Выберите по одной стратегии для каждого игрока.")
    # Целые тенге: процентная часть округляется вниз.
    studio_percent = ((26, 13), (36, 20))[a][b]
    client_percent = ((18, 10), (32, 38))[a][b]
    fixed_cost = (20_000, 65_000)[a]
    bonus = data["bonus"] if (a, b) == (1, 0) else 0
    budget = data["budget"]
    return (
        budget * studio_percent // 100 - fixed_cost + bonus,
        budget * client_percent // 100,
    )


def build_payoff_matrix(data):
    return [[calculate_payoff(a, b, data) for b in range(2)] for a in range(2)]


def find_best_responses(matrix):
    best_a = {
        (a, b)
        for a in range(2)
        for b in range(2)
        if matrix[a][b][0] >= matrix[1 - a][b][0]
    }
    best_b = {
        (a, b)
        for a in range(2)
        for b in range(2)
        if matrix[a][b][1] >= matrix[a][1 - b][1]
    }
    return best_a, best_b


def find_nash_equilibria(matrix):
    best_a, best_b = find_best_responses(matrix)
    return sorted(best_a & best_b)


def dilemma_matrix(data):
    validate_game_data(data, project=False)
    t, r, p, s = (data[key] for key in ("T", "R", "P", "S"))
    return [[(r, r), (s, t)], [(t, s), (p, p)]]


def play_round(strategy_a, strategy_b, history):
    actions = []
    for player, strategy in enumerate((strategy_a, strategy_b)):
        if strategy not in range(len(BEHAVIORS)):
            raise ValueError("Выберите доступную стратегию поведения.")
        if strategy == 2:
            action = history[-1]["actions"][1 - player] if history else 0
        else:
            action = strategy
        actions.append(action)
    return tuple(actions)


def run_repeated_game(rounds, strategy_a, strategy_b, data):
    if not isinstance(rounds, int) or not 10 <= rounds <= MAX_ROUNDS:
        raise ValueError("Укажите от 10 до 1000 раундов.")
    matrix = dilemma_matrix(data)
    history = []
    for number in range(1, rounds + 1):
        a, b = play_round(strategy_a, strategy_b, history)
        history.append({"round": number, "actions": (a, b), "payoffs": matrix[a][b]})
    return {
        "rounds": rounds,
        "strategies": (strategy_a, strategy_b),
        "parameters": dict(data),
        "history": history,
    }


def compare_strategies(results):
    summary = []
    for result in results:
        history = result["history"]
        rounds = result["rounds"]
        totals = tuple(sum(row["payoffs"][i] for row in history) for i in range(2))
        cooperation = tuple(
            sum(row["actions"][i] == 0 for row in history) for i in range(2)
        )
        summary.append(
            {
                "rounds": rounds,
                "strategies": result["strategies"],
                "totals": totals,
                "averages": tuple(total / rounds for total in totals),
                "cooperation": cooperation,
                "mutual": sum(tuple(row["actions"]) == (0, 0) for row in history),
            }
        )
    return summary


def compare_project_strategies(matrix):
    minimums = [min(payoff[0] for payoff in row) for row in matrix]
    safest = [a for a in range(2) if minimums[a] == max(minimums)]
    joint_max = max(sum(cell) for row in matrix for cell in row)
    joint = [
        (a, b) for a in range(2) for b in range(2) if sum(matrix[a][b]) == joint_max
    ]
    return {
        "minimums": minimums,
        "safest": safest,
        "joint": joint,
        "joint_max": joint_max,
    }


def run_experiments(data, pd_data):
    validate_game_data(data)
    validate_game_data(pd_data, project=False)
    budget = data["budget"]
    varied_budget = (
        min(MAX_BUDGET, budget + 300_000) if budget < MAX_BUDGET else budget - 300_000
    )
    bonus = data["bonus"]
    varied_bonus = (
        min(MAX_BONUS, bonus + 15_000) if bonus < MAX_BONUS else bonus - 15_000
    )
    experiments = []
    for number, name, parameters in (
        (1, "Базовая матрица проекта", dict(data)),
        (2, "Изменение бюджета", {**data, "budget": varied_budget}),
        (3, "Изменение выигрыша студии", {**data, "bonus": varied_bonus}),
    ):
        matrix = build_payoff_matrix(parameters)
        experiments.append(
            {
                "number": number,
                "name": name,
                "parameters": parameters,
                "matrix": matrix,
                "equilibria": find_nash_equilibria(matrix),
            }
        )
    matrix = dilemma_matrix(pd_data)
    experiments.append(
        {
            "number": 4,
            "name": "Один раунд дилеммы",
            "parameters": dict(pd_data),
            "matrix": matrix,
            "equilibria": find_nash_equilibria(matrix),
        }
    )
    for number, rounds in ((5, 10), (6, 50)):
        games = [
            run_repeated_game(rounds, a, b, pd_data)
            for a in range(len(BEHAVIORS))
            for b in range(len(BEHAVIORS))
        ]
        experiments.append(
            {
                "number": number,
                "name": f"Повторяющаяся игра · {rounds} раундов",
                "parameters": {**pd_data, "rounds": rounds},
                "games": games,
                "summary": compare_strategies(games),
            }
        )
    base_matrix = experiments[0]["matrix"]
    experiments.append(
        {
            "number": 7,
            "name": "Выбор стратегии проекта",
            "parameters": dict(data),
            "matrix": base_matrix,
            "equilibria": experiments[0]["equilibria"],
            "comparison": compare_project_strategies(base_matrix),
        }
    )
    return experiments


def analyze_matrix(matrix, probability=0.5, criterion="maximin"):
    """Two-player 2×2 game plus transparent decision criteria.

    probability is a user-supplied scenario for column zero, not a prediction.
    """
    from math import isfinite

    if (
        not isinstance(matrix, (list, tuple))
        or len(matrix) != 2
        or any(not isinstance(row, (list, tuple)) or len(row) != 2 for row in matrix)
        or any(
            not isinstance(cell, (list, tuple))
            or len(cell) != 2
            or any(type(v) not in (int, float) or not isfinite(v) for v in cell)
            for row in matrix
            for cell in row
        )
    ):
        raise ValueError(
            "Нужна матрица два на два с двумя конечными выигрышами в каждой ячейке."
        )
    if (
        type(probability) not in (int, float)
        or not isfinite(probability)
        or not 0 <= probability <= 1
    ):
        raise ValueError("Вероятность сценария должна быть от нуля до единицы.")
    if criterion not in ("maximin", "regret", "expected"):
        raise ValueError("Выберите критерий решения.")
    a = [[cell[0] for cell in row] for row in matrix]
    floors = [min(row) for row in a]
    regrets = [max(max(a[0][j], a[1][j]) - a[i][j] for j in range(2)) for i in range(2)]
    expected = [probability * row[0] + (1 - probability) * row[1] for row in a]
    values = {"maximin": floors, "regret": [-v for v in regrets], "expected": expected}[
        criterion
    ]
    best = max(values)
    recommended = [i for i, v in enumerate(values) if abs(v - best) < 1e-8]
    pareto = []
    for i in range(2):
        for j in range(2):
            current = matrix[i][j]
            if not any(
                other[0] >= current[0]
                and other[1] >= current[1]
                and (other[0] > current[0] or other[1] > current[1])
                for row in matrix
                for other in row
            ):
                pareto.append((i, j))
    mixed = None
    da = a[0][0] - a[0][1] - a[1][0] + a[1][1]
    db = matrix[0][0][1] - matrix[0][1][1] - matrix[1][0][1] + matrix[1][1][1]
    if da and db:
        q = (a[1][1] - a[0][1]) / da
        p = (matrix[1][1][1] - matrix[1][0][1]) / db
        if 0 < p < 1 and 0 < q < 1:
            mixed = {
                "studio_first": p,
                "client_first": q,
                "expected_studio": q * a[0][0] + (1 - q) * a[0][1],
                "expected_client": p * matrix[0][0][1] + (1 - p) * matrix[1][0][1],
            }
    delta0 = a[1][1] - a[0][1]
    delta1 = a[1][0] - a[0][0]
    crossing = -delta0 / (delta1 - delta0) if delta1 != delta0 else None
    if crossing is not None and not 0 <= crossing <= 1:
        crossing = None
    return {
        "criterion": criterion,
        "scenario_probability": probability,
        "recommended": recommended,
        "worst_cases": floors,
        "max_regrets": regrets,
        "expected": expected,
        "pure_nash": find_nash_equilibria(matrix),
        "mixed_nash": mixed,
        "pareto": pareto,
        "switch_probability": crossing,
        "limitation": "Выигрыши — учебная модель, а вероятность сценария задаёт пользователь. Это не прогноз дохода или поведения клиента.",
    }


def project_recommendation(data, probability=0.5, criterion="maximin"):
    validate_game_data(data)
    matrix = build_payoff_matrix(data)
    result = analyze_matrix(matrix, probability, criterion)
    scenarios = []
    for name, change in [
        ("Бюджет −20%", {"budget": max(1, round(data["budget"] * 0.8))}),
        ("Базовый сценарий", {}),
        ("Бюджет +20%", {"budget": min(MAX_BUDGET, round(data["budget"] * 1.2))}),
        ("Без бонуса", {"bonus": 0}),
        ("Бонус +15 000", {"bonus": min(MAX_BONUS, data["bonus"] + 15000)}),
    ]:
        parameters = {**data, **change}
        analysis = analyze_matrix(
            build_payoff_matrix(parameters), probability, criterion
        )
        scenarios.append(
            {
                "name": name,
                "parameters": parameters,
                "recommended": analysis["recommended"],
            }
        )
    result["matrix"] = matrix
    result["parameters"] = dict(data)
    result["sensitivity"] = scenarios
    result["stable_scenarios"] = sum(
        r["recommended"] == result["recommended"] for r in scenarios
    )
    return result
