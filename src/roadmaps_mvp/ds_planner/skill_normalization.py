"""Versioned, evidence-reviewed vocabulary for the Data Science knowledge graph."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

from roadmaps_mvp.drive_roadmap import SKILL_COVERAGE
from roadmaps_mvp.normalize import DEFAULT_ALIAS_GROUPS, normalize_lookup_key

NORMALIZATION_VERSION = "ds-skills-v2"

ALIAS_GROUPS = (
    "programming_basics basic_programming programming_fundamentals",
    "python_programming_basics python_basics",
    "data_structures_algorithms data_structures_and_algorithms algorithms_data_structures algorithms_and_data_structures",
    "probability_and_statistics probability_statistics",
    "probability_theory_basics probability_theory_fundamentals probability_theory",
    "databases_basics database_fundamentals database_basics",
    "random_variables_distributions random_variables_and_distributions",
    "git_version_control version_control_git git_basics",
)
ALIASES = {
    alias: group.split()[-1] for group in ALIAS_GROUPS for alias in group.split()
}
ALIASES.update(
    {
        alias: target
        for target, aliases in DEFAULT_ALIAS_GROUPS.items()
        for alias in aliases
    }
)


# Review scope: the source catalog uses these variants for the same prerequisite
# or documented skill. Level distinctions remain on the individual facts.
REVIEWED_ALIASES = {
    "algorithms_and_computation_methods": (
        "algorithms_and_computation",
        "algorithms_computation_methods",
        "Алгоритми та методи обчислень",
    ),
    "computer_networks_fundamentals": (
        "computer_networks_basics",
        "computer_networking_basics",
        "Основи комп'ютерних мереж",
    ),
    "operating_systems_fundamentals": (
        "operating_systems_basics",
        "Основи операційних систем",
    ),
    "school_mathematics": (
        "high_school_mathematics",
        "secondary_school_mathematics",
        "Шкільна математика",
    ),
    "school_physics": ("high_school_physics",),
    "world_history_basics": (
        "world_history_fundamentals",
        "secondary_school_world_history",
    ),
    "ukrainian_history_basics": (
        "ukrainian_history_fundamentals",
        "secondary_school_history_of_ukraine",
    ),
    "ukrainian_language_school": ("ukrainian_language_secondary_school",),
    "algorithm_complexity_analysis": (
        "algorithms_complexity",
        "Аналіз складності алгоритмів",
    ),
    "algorithm_theory_basics": (
        "algorithms_basics",
        "algorithms_and_complexity_basics",
        "algorithm_theory",
        "Основи теорії алгоритмів",
    ),
    "function_definition_and_calls": ("function_definition_and_calling",),
    "calculus": (
        "differential_and_integral_calculus",
        "Диференціальне та інтегральне числення",
    ),
    "probability_statistics": ("probability_and_statistics_basics",),
    "os_administration_basics": ("os_administration",),
    "computer_literacy": ("basic_computer_literacy",),
    "english_b1": ("english_b1_level",),
    "information_theory_and_coding": (
        "information_and_coding_theory",
        "information_theory",
    ),
}
REVIEW_DETAILS = {
    "algorithms_and_computation_methods": "AI methods: ‘базові знання з алгоритмів та методів обчислень’; Computer Systems: basic computational numerical methods and analysis of algorithms.",
    "computer_networks_fundamentals": "Electronics, distributed C++, network management, voting and IoT syllabi explicitly name ‘комп’ютерні мережі’ as the same foundational subject.",
    "operating_systems_fundamentals": "Networks, electronics, distributed programming and Linux explicitly require ‘операційні системи’; documented GNU/Linux fundamentals retain level 1 when that is all the source supports.",
    "school_mathematics": "Introductory algorithms, algebra and high mathematics syllabi name secondary-school mathematics, arithmetic/algebra or general school-level preparation. No prior university outcome is implied.",
    "school_physics": "Physics and physical computing prerequisites explicitly refer to school physics; absence of school evidence remains external preparation.",
    "world_history_basics": "History of Science and Technology prerequisites refer to school world history.",
    "ukrainian_history_basics": "History of Science and Technology prerequisite descriptions refer to school history of Ukraine.",
    "ukrainian_language_school": "Professional Ukrainian language prerequisites require school-level Ukrainian language knowledge.",
    "algorithm_complexity_analysis": "Computer modelling explicitly specifies time and space complexity; algorithm courses document both Big-O dimensions.",
    "algorithm_theory_basics": "Networks, electronics, modeling and industrial robotics explicitly name ‘Теорія алгоритмів’; requirements retain their individual levels.",
    "function_definition_and_calls": "Programming Part 1 lecture 6 defines methods, passes parameters and calls methods; Part 2 requires basic definitions and calls.",
    "calculus": "Probability statistics prerequisites explicitly specify differential and integral calculus, including differentiation of CDFs and integration of densities. The existing calculus ID covers this foundation.",
    "probability_statistics": "Computer Networks explicitly names ‘Теорія ймовірностей та математична статистика’; both probability and statistics remain necessary.",
    "os_administration_basics": "Database and industrial robotics prerequisites state use of a computer at administrator level; blockchain names OS administration. Required levels remain separate.",
    "computer_literacy": "Practical electronics and programming introduction require basic computer literacy/operation. No university evidence is inferred from this label.",
    "english_b1": "English proficiency CEFR B1 is explicitly common; B1+ and B2 remain distinct.",
    "information_theory_and_coding": "Blockchain's bare information_theory ID has the explicit Ukrainian label and evidence ‘теорія інформації та кодування’, identical to voting and multiservice networks prerequisites in this catalog.",
}
ALIASES.update(
    {
        normalize_lookup_key(alias): target
        for target, aliases in REVIEWED_ALIASES.items()
        for alias in aliases
    }
)

CANONICAL_LABELS = {
    "algorithms_and_computation_methods": (
        "Алгоритми та методи обчислень",
        "Algorithms and computation methods",
    ),
    "computer_networks_fundamentals": (
        "Основи комп’ютерних мереж",
        "Computer networks fundamentals",
    ),
    "operating_systems_fundamentals": (
        "Основи операційних систем",
        "Operating systems fundamentals",
    ),
    "school_mathematics": ("Шкільна математика", "School-level mathematics"),
    "school_physics": ("Шкільна фізика", "School-level physics"),
    "world_history_basics": ("Основи всесвітньої історії", "World history basics"),
    "ukrainian_history_basics": ("Основи історії України", "History of Ukraine basics"),
    "ukrainian_language_school": (
        "Українська мова (шкільний рівень)",
        "School-level Ukrainian",
    ),
    "english_b1": ("Англійська мова (B1)", "English proficiency B1"),
    "algorithms_and_data_structures": (
        "Алгоритми та структури даних",
        "Algorithms and data structures",
    ),
    "procedural_programming": ("Процедурне програмування", "Procedural programming"),
    "algorithm_complexity_analysis": (
        "Аналіз складності алгоритмів",
        "Algorithm complexity analysis",
    ),
    "algorithm_theory_basics": (
        "Основи теорії алгоритмів",
        "Theory of algorithms fundamentals",
    ),
    "function_definition_and_calls": (
        "Оголошення та виклик функцій",
        "Function definition and calls",
    ),
    "calculus": (
        "Диференціальне та інтегральне числення",
        "Differential and integral calculus",
    ),
    "set_theory_basics": ("Основи теорії множин", "Set theory basics"),
    "multivariable_calculus": (
        "Диференціальне та інтегральне числення багатьох змінних",
        "Multivariable calculus",
    ),
    "information_theory_and_coding": (
        "Теорія інформації та кодування",
        "Information and coding theory",
    ),
    "probability_statistics": (
        "Теорія ймовірностей та математична статистика",
        "Probability and mathematical statistics",
    ),
    "os_administration_basics": (
        "Основи адміністрування ОС",
        "OS administration basics",
    ),
    "computer_literacy": ("Комп’ютерна грамотність", "Computer literacy"),
    "data_structures": ("Структури даних", "Data structures"),
    "control_flow": ("Керування потоком виконання", "Control flow"),
    "numerical_methods": ("Чисельні методи", "Numerical methods"),
    "optimization_methods": ("Методи оптимізації", "Optimization methods"),
    "calculus_derivatives_gradients": (
        "Похідні та градієнти",
        "Derivatives and gradients",
    ),
    "calculus_optimization": (
        "Математичний аналіз та оптимізація",
        "Calculus and optimization",
    ),
    "virtual_machine_management": (
        "Створення та налаштування віртуальних машин",
        "Virtual machine management",
    ),
    "relational_database_basics": (
        "Основи реляційних баз даних та SQL",
        "Relational database and SQL basics",
    ),
}


def reviewed_label(skill: str, language: str = "uk") -> str | None:
    labels = CANONICAL_LABELS.get(canonical(skill))
    return labels[0 if language == "uk" else 1] if labels else None


def normalization_origin(raw_id: str) -> str | None:
    target = canonical(raw_id)
    if normalize_lookup_key(raw_id) == target:
        return None
    return REVIEW_DETAILS.get(target, "Reviewed catalog alias for the same skill ID.")


def canonical(skill: str) -> str:
    normalized = normalize_lookup_key(skill)
    return ALIASES.get(normalized, normalized)


@dataclass(frozen=True)
class CoverageRule:
    target: str
    sources: tuple[str, ...]
    cap: int = 2
    cross_course: bool = False

    @property
    def id(self) -> str:
        return f"{self.target}<-{'+'.join(self.sources)}" + (
            ":cross-course" if self.cross_course else ""
        )


# Multi-source rules below require evidence in the same course. Broad mathematics
# and probability/statistics may explicitly combine independently documented subjects.
_RULES = [
    ("python_basics", "python_programming"),
    ("programming_fundamentals", "structured_programming"),
    ("programming_fundamentals", "c_control_structures recursive_algorithms"),
    ("programming_fundamentals", "python_programming data_structures_manipulation"),
    ("algorithms_and_data_structures", "sorting_algorithms tree_data_structures"),
    (
        "algorithms_and_data_structures",
        "array_algorithms data_structure_implementation",
    ),
    (
        "linear_algebra",
        "matrix_operations linear_systems_solving vector_algebra_operations",
    ),
    ("linear_algebra", "matrix_algebra linear_systems_solving vector_algebra"),
    ("analytic_geometry", "line_plane_equations second_order_curves"),
    ("calculus", "differential_calculus integral_calculus"),
    ("calculus", "single_variable_calculus"),
    ("programming_fundamentals", "c_programming_basics structured_programming"),
    ("programming_fundamentals", "c_basic_syntax c_control_structures c_functions"),
    (
        "mathematical_analysis",
        "multivariable_differentiation definite_integral_computation",
    ),
    (
        "sql_joins_and_aggregation",
        "sql_joins_and_subqueries sql_aggregation_and_analytics",
    ),
    ("calculus", "derivative_computation definite_integral_computation"),
    (
        "calculus",
        "differential_calculus_single_variable definite_integration_applications",
    ),
    ("mathematical_analysis", "calculus multivariable_differentiation"),
    ("mathematical_analysis", "calculus multivariable_differential_calculus"),
    ("higher_mathematics", "linear_algebra calculus"),
    ("mathematics_fundamentals", "linear_algebra calculus"),
    ("discrete_mathematics", "set_theory boolean_algebra graph_theory_basics"),
    (
        "probability_theory",
        "conditional_probability_and_bayes_theorem discrete_probability_distributions continuous_probability_distributions",
    ),
    (
        "random_variables_and_distributions",
        "univariate_random_variables_analysis discrete_probability_distributions continuous_probability_distributions",
    ),
    ("probability_statistics", "probability_theory statistical_inference"),
    ("probability_statistics", "probability_theory statistical_hypothesis_testing"),
    ("probability_statistics", "probability_theory parametric_hypothesis_testing"),
    ("basic_sql_querying", "sql_queries"),
    ("basic_sql_querying", "sql_querying_basic"),
    ("basic_sql_querying", "sql_querying_and_filtering"),
    ("relational_data_modeling", "relational_database_design"),
    ("relational_data_modeling", "logical_relational_schema_design"),
    ("database_basics", "relational_data_modeling basic_sql_querying"),
    ("data_analysis_basics", "regression_modeling statistical_hypothesis_testing"),
    ("data_analysis_basics", "data_cleaning data_manipulation_pandas"),
]

# Explicit evidence-grounded additions. Each tuple requires every named outcome.
# Default is within one completed course; the two explicitly broad cross-course
# mathematical rules may use different completed sources and retain each source.
REVIEWED_COVERAGE = (
    (
        "algorithms_and_data_structures",
        "array_algorithms search_algorithms sorting_algorithms_elementary stack_queue_deque linked_list_operations algorithm_complexity_analysis",
        2,
        False,
        "121 ІПІ Algorithms part 1: documented arrays, searching, sorting, stack/queue/deque, linked lists and complexity.",
    ),
    (
        "algorithms_and_data_structures",
        "sorting_algorithms tree_and_heap_data_structures graph_algorithms hash_tables",
        2,
        False,
        "121 ІПІ Algorithms part 2: sorting, tree/heap structures, graph algorithms and hash tables.",
    ),
    (
        "algorithms_and_data_structures",
        "arrays_and_matrices searching_algorithms sorting_algorithms algorithm_complexity_analysis",
        1,
        False,
        "121 ОТ Algorithms part 1 documents array algorithms and search/sort/complexity; advanced structures are covered in part 2, so credit is introductory.",
    ),
    (
        "algorithms_and_data_structures",
        "linked_lists stacks_and_queues tree_data_structures graph_traversal",
        2,
        False,
        "121 ОТ Algorithms part 2: linked lists, stacks/queues, trees and graph traversal.",
    ),
    (
        "algorithms_and_data_structures",
        "array_sorting data_structure_selection linked_list_implementation algorithm_complexity_analysis",
        2,
        False,
        "126 Theory of Algorithms: sorting, data-structure selection, linked list implementation and complexity.",
    ),
    (
        "algorithms_and_computation_methods",
        "fundamental_algorithm_structures algorithm_complexity_analysis iterative_approximate_algorithms",
        2,
        False,
        "121 ІПІ Algorithms part 1: lectures 3–5 and practical work, lecture 7 approximate computations/error, lecture 12–15 complexity.",
    ),
    (
        "algorithms_and_computation_methods",
        "algorithm_design algorithm_complexity_analysis numerical_root_finding numerical_linear_systems",
        2,
        False,
        "123 Algorithms and Methods of Computation: syllabus pages 6 and 8, algorithm flowchart, complexity analysis, equation and linear-system methods.",
    ),
    (
        "computer_networks_fundamentals",
        "computer_systems_networks_basics",
        2,
        False,
        "121 ІПІ Computer systems/networks outcome explicitly covers network models/topologies, basic configuration and simulation, pages 2,3,5.",
    ),
    (
        "computer_networks_fundamentals",
        "osi_and_tcp_ip_architecture ip_and_mac_addressing dynamic_routing_protocols",
        2,
        False,
        "126 F6.02 networks course explicit OSI/TCP-IP, addressing and RIP/EIGRP/OSPF.",
    ),
    (
        "computer_networks_fundamentals",
        "network_architectures_and_models ip_addressing_and_subnetting ip_routing_and_routing_protocols",
        2,
        False,
        "126 F6.03 networks course explicit models, IPv4/IPv6 addressing and packet routing.",
    ),
    (
        "computer_networks_fundamentals",
        "layered_network_architecture ip_networking_fundamentals",
        1,
        False,
        "126 Operating Systems lectures 13–15 teach layers, IP addressing and services at introductory level.",
    ),
    (
        "operating_systems_fundamentals",
        "operating_system_architecture process_thread_lifecycle virtual_memory_management file_system_organization",
        2,
        False,
        "126 Operating Systems documented architecture, processes, virtual memory and file systems. Source outcomes at level 1 retain level 1.",
    ),
    (
        "operating_systems_fundamentals",
        "os_kernel_architecture os_process_management virtual_memory_management file_system_internals",
        2,
        False,
        "121 ОТ Operating Systems Design and Implementation provides documented kernel, processes, memory and file system implementation.",
    ),
    (
        "set_theory_basics",
        "set_theory",
        2,
        False,
        "Discrete mathematics lectures 4–5 document algebra and operations on sets.",
    ),
    (
        "set_theory_basics",
        "set_theory_combinatorics_basics",
        2,
        False,
        "121 ІПІ Mathematical Analysis part 1 lectures 1–2 and practical 1 cover operations on sets and combinatorics.",
    ),
    (
        "combinatorics_basics",
        "set_theory_combinatorics_basics",
        1,
        False,
        "Mathematical Analysis part 1 includes basic combinatorics, induction and binomial theorem in early lectures and practical work.",
    ),
    (
        "multivariable_calculus",
        "multivariable_differential_calculus multiple_integrals",
        2,
        False,
        "121 ОТ Mathematical Analysis part 2 covers derivatives of several variables and double/triple integrals.",
    ),
    (
        "multivariable_calculus",
        "multivariable_differentiation double_integral",
        2,
        False,
        "121 ІПІ Mathematical Analysis part 2 explicitly covers partial derivatives and double integration.",
    ),
    (
        "calculus_basics",
        "calculus",
        1,
        False,
        "Computing graphics prerequisite names equations, derivatives and integrals; calculus alone establishes basic awareness.",
    ),
    (
        "calculus_basics",
        "calculus linear_systems_solving",
        2,
        True,
        "Computing graphics prerequisite names solving equations, derivatives and integrals; both calculus and documented solving systems are needed across completed courses.",
    ),
    (
        "higher_mathematics_basics",
        "higher_mathematics",
        1,
        False,
        "Higher mathematics supplies basic awareness, without assuming special topics required at level 2.",
    ),
    (
        "algorithm_theory_basics",
        "algorithm_design algorithm_complexity_analysis",
        2,
        False,
        "126 Theory of Algorithms: documented algorithm design and complexity analysis.",
    ),
    (
        "algorithm_theory_basics",
        "fundamental_algorithm_structures algorithm_complexity_analysis",
        2,
        False,
        "121 ІПІ Algorithms part 1: linear/branching/cyclic algorithms and complexity evaluation.",
    ),
    (
        "algorithm_theory_basics",
        "structured_programming algorithm_complexity_analysis",
        2,
        False,
        "121 ОТ Algorithms part 1: branching and loops plus time/space complexity.",
    ),
    (
        "algorithmic_thinking",
        "mathematical_problem_modeling algorithm_design",
        2,
        False,
        "126 Theory of Algorithms documents formalization and algorithm representation, matching System Software flowchart prerequisite.",
    ),
    (
        "data_structures",
        "data_structure_implementation",
        2,
        False,
        "121 ІПІ Programming methodology practical work builds and uses data structures.",
    ),
    (
        "data_structures",
        "algorithms_and_data_structures",
        2,
        False,
        "Documented combined algorithms/data structures at basic level supports structure-use prerequisite.",
    ),
    (
        "data_structures",
        "data_structure_selection linked_list_implementation",
        2,
        False,
        "126 Theory of Algorithms documents choosing and implementing data structures.",
    ),
    (
        "control_flow",
        "conditional_logic loop_programming",
        2,
        False,
        "126 Programming part 1 documents conditional and iterative flow.",
    ),
    (
        "control_flow",
        "structured_programming",
        2,
        False,
        "Structured programming documented outputs explicitly include branches and loops.",
    ),
    (
        "control_flow",
        "c_control_structures",
        2,
        False,
        "C control structures explicitly include conditionals and loops.",
    ),
    (
        "procedural_programming",
        "structured_programming functions_and_parameter_passing",
        2,
        False,
        "121 ОТ Programming part 1 documents structured control, functions and parameter passing.",
    ),
    (
        "procedural_programming",
        "c_control_structures c_functions",
        2,
        False,
        "121 ІПІ Programming part 1 documents conditional/iterative C control and defining/calling functions.",
    ),
    (
        "procedural_programming",
        "conditional_logic loop_programming function_definition_and_calls",
        2,
        False,
        "126 Programming part 1 documents procedural control and function definition/calls.",
    ),
    (
        "function_definition_and_calls",
        "functions_and_parameter_passing",
        2,
        False,
        "121 ОТ introductory programming documents creation and parameter passing of functions.",
    ),
    (
        "function_definition_and_calls",
        "c_functions",
        2,
        False,
        "121 ІПІ introductory programming documents structure, return operator and calling of C functions.",
    ),
    (
        "virtual_machine_management",
        "virtualization_management",
        2,
        False,
        "Infrastructure course explicitly builds virtualized VMware environments.",
    ),
    (
        "virtual_machine_management",
        "os_installation_virtualization",
        1,
        False,
        "Linux practical demonstrates OS installation into VirtualBox; modifying VMs at level 2 is not established by this alone.",
    ),
    (
        "relational_database_basics",
        "relational_database_design_and_sql",
        2,
        False,
        "Backend course combines relational database design and SQL DML.",
    ),
    (
        "relational_database_basics",
        "relational_database_design basic_sql_querying",
        2,
        False,
        "Databases course documents relational design and SQL queries.",
    ),
    (
        "relational_database_basics",
        "relational_data_modeling basic_sql_querying",
        2,
        False,
        "Relational modeling and SQL must both be documented.",
    ),
    (
        "os_administration_basics",
        "linux_system_administration",
        2,
        False,
        "Linux practical sections 6–7 document scheduling, logging, boot and administration.",
    ),
    (
        "os_administration_basics",
        "local_user_group_administration file_permission_configuration local_security_policy_configuration",
        2,
        False,
        "126 Operating Systems documents Windows administration of users, permissions and policies.",
    ),
    (
        "processor_architecture",
        "processor_architecture_analysis",
        2,
        False,
        "123 Computer Architecture part 2 documents RISC/CISC processor functional organization.",
    ),
    (
        "numerical_methods",
        "scalar_root_finding ode_single_step_methods",
        2,
        False,
        "126 Numerical Methods explicitly solves nonlinear algebraic and ordinary differential equations.",
    ),
    (
        "numerical_methods",
        "numerical_root_finding numerical_differential_equations",
        2,
        False,
        "123 Algorithms and Methods of Computation documents root finding and differential-equation methods at source levels 2 and 1.",
    ),
    (
        "optimization_methods",
        "gradient_descent_methods one_dimensional_search_methods",
        2,
        False,
        "121 ІПІ Optimization Methods documents gradient descent and one-dimensional search.",
    ),
    (
        "optimization_methods",
        "derivative_free_optimization gradient_based_optimization",
        2,
        False,
        "126 Numerical Methods documents both derivative-free and gradient methods.",
    ),
    (
        "calculus_derivatives_gradients",
        "derivative_computation gradient_hessian_computation",
        2,
        True,
        "Derivative calculation from calculus and documented gradient/Hessian calculations from optimization may be combined across completed courses.",
    ),
    (
        "calculus_derivatives_gradients",
        "differential_calculus_single_variable multivariable_differential_calculus gradient_hessian_computation",
        2,
        True,
        "Explicit single/multivariable differentiation plus explicit gradient/Hessian calculation.",
    ),
    (
        "calculus_optimization",
        "calculus_derivatives_gradients optimization_methods",
        2,
        True,
        "Both derivative/gradient calculus and documented optimization methods are required; they may come from separate completed courses.",
    ),
    (
        "differential_equations",
        "ordinary_differential_equations_solving",
        2,
        False,
        "Documented ordinary differential-equation solving matches the circuits prerequisite scope.",
    ),
)

CROSS = {"higher_mathematics", "mathematics_fundamentals", "probability_statistics"}
RULES = (
    tuple(
        CoverageRule(
            canonical(k), tuple(map(canonical, s.split())), cross_course=k in CROSS
        )
        for k, s in _RULES
    )
    + (
        CoverageRule(
            "calculus",
            ("derivative_computation", "definite_integral_computation"),
            cross_course=True,
        ),
    )
    + tuple(
        CoverageRule(canonical(k), tuple(map(canonical, s)), cap)
        for k, rules in SKILL_COVERAGE.items()
        for cap, s in rules
    )
    + tuple(
        CoverageRule(canonical(k), tuple(map(canonical, s.split())), cap, cross)
        for k, s, cap, cross, _ in REVIEWED_COVERAGE
    )
)


def fingerprint_json(value) -> str:
    return sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def catalog_fingerprint(records) -> str:
    return fingerprint_json(
        [(i, sha256(records[i].path.read_bytes()).hexdigest()) for i in sorted(records)]
    )


def normalization_fingerprint() -> str:
    return fingerprint_json(
        [NORMALIZATION_VERSION, ALIASES, [asdict(rule) for rule in RULES]]
    )


def load_review_candidates(records) -> dict:
    path = Path(__file__).with_name("normalization_candidates.json")
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if (
            data.get("version") != NORMALIZATION_VERSION
            or data.get("catalog_sha256") != catalog_fingerprint(records)
            or data.get("normalization_sha256") != normalization_fingerprint()
        ):
            return {}
        return data.get("candidates", {})
    except (OSError, ValueError, TypeError, AttributeError):
        return {}
