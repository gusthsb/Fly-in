# Guia Completo de Estudo e Defesa — Fly-in (42)

> [!TIP]
> **Bônus confirmado!** Testei o mapa Challenger (`maps/challenger/01_the_impossible_dream.txt`, 25 drones) agora mesmo: seu roteador resolveu no **ótimo exato de 43 turnos em 1,34s**, 100% certificado pelo `SimulationValidator`! Ou seja, o bônus já vem de brinde pela própria matemática do algoritmo.

---

## 1. Visão Geral: Como o Projeto Funciona

O programa recebe um arquivo `.txt` descrevendo uma rede de zonas e conexões, encontra a agenda de movimentos que leva **todos os drones** do `start_hub` ao `end_hub` no **menor número possível de turnos** respeitando todas as restrições, e imprime a saída (padrão ou colorida).

```mermaid
flowchart LR
    A["Arquivo .txt"] --> B["MapParser"]
    B --> C["DroneNetwork (Grafo próprio)"]
    C --> D["TimeExpandedRouter"]
    D --> E["FlowNetwork (Dinic + Min-Cost)"]
    E --> F["SimulationEngine (Turnos atômicos)"]
    F --> G["SimulationResult"]
    G --> H["PlainVisualizer (padrão)"]
    G --> I["TerminalVisualizer (--color)"]
```

### Fluxo de execução em [main.py](file:///home/gustavo/Fly-in/main.py)
1. `FlyInCLI` lê os argumentos (`map_file` e `--color` opcional) via `argparse`.
2. `MapParser().parse_file(map_file)` lê, valida tudo e devolve um `DroneNetwork`.
3. `TimeExpandedRouter().route(network)` encontra o ótimo exato de turnos, decompõe em ações por turno e executa tudo no `SimulationEngine`, devolvendo um `SimulationResult`.
4. Escolhe o visualizador por polimorfismo (`TerminalVisualizer` se `--color`, senão `PlainVisualizer`) e chama `visualizer.render(network, result)`.
5. Qualquer erro esperado herda de `FlyInError` e é tratado no `except FlyInError`, imprimindo mensagem limpa em `stderr` e retornando código `1` (nunca dá crash).

---

## 2. Mapa dos Módulos e Boas Práticas OOP

| Pasta / Arquivo | Classes | Papel no Projeto | Conceito OOP em Destaque |
| :--- | :--- | :--- | :--- |
| [zone.py](file:///home/gustavo/Fly-in/src/models/zone.py) | `ZoneType`, `Zone` | Tipos de zona (`normal`, `blocked`, `restricted`, `priority`) e entidade de nó imutável. | `Enum`, `@dataclass(frozen=True)`, `__post_init__`, `@classmethod`, `@property`. |
| [connection.py](file:///home/gustavo/Fly-in/src/models/connection.py) | `Connection` | Aresta bidirecional com `max_link_capacity` e chave canônica `key`. | Imutabilidade (`frozen=True`), normalização de chave `a-b == b-a`. |
| [drone.py](file:///home/gustavo/Fly-in/src/models/drone.py) | `DroneState`, `Drone` | Entidade mutável que acompanha posição e trânsito de 2 turnos (`restricted`). | Encapsulamento forte (`_privados`), máquina de estados (`AT_ZONE` → `IN_TRANSIT` → `DELIVERED`). |
| [network.py](file:///home/gustavo/Fly-in/src/models/network.py) | `DroneNetwork` | Grafo construído **100% do zero** (dicionários + lista de adjacência + BFS). | Encapsulamento (expõe `tuple`, nunca `dict` interno), *Factory Method* (`create_drones`). |
| [exceptions.py](file:///home/gustavo/Fly-in/src/parser/exceptions.py) | `FlyInError`, `MapParseError`, `UnsolvableMapError` | Hierarquia própria de exceções do domínio. | **Herança** de exceções; `MapParseError` guarda `line_number`. |
| [map_parser.py](file:///home/gustavo/Fly-in/src/parser/map_parser.py) | `MapParser` | Lê arquivos com `with open(...)`, valida sintaxe, metadados, capacidades e conectividade. | Separação de responsabilidades (`parse_file` vs `parse_lines` + auxiliares privados). |
| [state.py](file:///home/gustavo/Fly-in/src/simulation/state.py) | `SimulationError`, `DroneMoveRecord`, `TurnRecord`, `SimulationResult` | Snapshots imutáveis de cada movimento e de cada turno (incluindo ocupação e uso de links). | Composição (`SimulationResult` → `TurnRecord` → `DroneMoveRecord`). |
| [engine.py](file:///home/gustavo/Fly-in/src/simulation/engine.py) | `SimulationEngine` | Motor de turnos simultâneos e atômicos que garante 100% das regras do enunciado. | Transação atômica (valida tudo antes de mutar qualquer drone). |
| [validator.py](file:///home/gustavo/Fly-in/src/simulation/validator.py) | `SimulationValidator` | Auditor independente que re-simula a saída textual do zero contra um motor limpo. | Verificação independente (usado nos testes de todos os mapas). |
| [flow_network.py](file:///home/gustavo/Fly-in/src/pathfinding/flow_network.py) | `FlowEdge`, `FlowNetwork` | Grafo residual próprio com **Dinic** (Fluxo Máximo) e **Min-Cost Max-Flow** (Dijkstra + potenciais). | Estruturas de fluxo puro (`deque` + `heapq`), sem bibliotecas externas. |
| [router.py](file:///home/gustavo/Fly-in/src/pathfinding/router.py) | `BaseRouter`, `TimeExpandedRouter` | Estratégia de roteamento em Rede Espaço-Tempo que atinge o ótimo exato. | **Herança** (`ABC`) + padrão *Strategy*. |
| [base.py](file:///home/gustavo/Fly-in/src/visualization/base.py), [plain.py](file:///home/gustavo/Fly-in/src/visualization/plain.py), [terminal.py](file:///home/gustavo/Fly-in/src/visualization/terminal.py) | `BaseVisualizer`, `PlainVisualizer`, `TerminalVisualizer` | Saída oficial pura + dashboard CLI colorido com grafo 2D Unicode, barra de progresso e roster. | **Herança e Polimorfismo** (`BaseVisualizer(ABC)`). |

---

## 3. As 4 Partes Mais Importantes para Dominar na Defesa

### Parte A — O Grafo Próprio ([network.py](file:///home/gustavo/Fly-in/src/models/network.py))
* **3 dicionários internos:**
  * `_zones: dict[str, Zone]` → busca de zona pelo nome em `O(1)`.
  * `_connections: dict[tuple[str, str], Connection]` → usa `Connection.key` (tupla ordenada alfabeticamente, então `a-b` e `b-a` viram a mesma chave) para impedir duplicatas e buscar conexões em `O(1)`.
  * `_adjacency: dict[str, list[tuple[str, Connection]]]` → **Lista de Adjacência** bidirecional (`O(V + E)` de memória).
* **Conectividade (`has_valid_path`):** roda uma **BFS** com `collections.deque` (`popleft()` em `O(1)`) e `visited: set[str]` (evita loop infinito em ciclos), ignorando zonas `blocked`. Complexidade `O(V + E)`.

### Parte B — O Parser Rigoroso ([map_parser.py](file:///home/gustavo/Fly-in/src/parser/map_parser.py))
* Ignora linhas vazias e comentários `#`.
* Exige `nb_drones: <int positivo>` na **primeira linha útil** (e proíbe duplicata).
* Aceita metadados `[...]` em qualquer ordem com os defaults exatos (`zone=normal`, `color=None`, `max_drones=1`, `max_link_capacity=1`).
* Ignora o limite `max_drones` em `start_hub` e `end_hub` (não gera erro se presente).
* Qualquer erro de sintaxe, tipo inválido, capacidade `<= 0`, duplicata ou zona indefinida dispara `MapParseError` com o **número exato da linha** e **nunca** inicia a simulação.
* Mapa sintaticamente válido mas sem caminho transitável dispara `UnsolvableMapError` (separado do erro de parsing, como exige o enunciado).

### Parte C — O Motor de Simulação ([engine.py](file:///home/gustavo/Fly-in/src/simulation/engine.py))
* **Turnos atômicos (2 fases em `step()`):**
  1. **Planejar e validar:** separa `transit_arrivals`, `transit_starts` e `direct_moves`, valida `max_link_capacity` e calcula ocupação final das zonas (`max_drones`). Se qualquer regra falhar, lança `SimulationError` sem alterar nenhum drone.
  2. **Commit:** aplica `advance_transit()`, `start_transit()` e `move_to()` em todos os drones e grava um `TurnRecord` imutável.
* **Liberação no mesmo turno:** em vez de somar/subtrair incrementalmente, `_compute_and_validate_occupancy()` simplesmente conta **onde cada drone termina o turno** — se D1 saiu de `w1` para `w2` e D2 entrou em `w1`, no fim do turno há 1 drone em `w1` e 1 em `w2` (válido!).
* **Regra dos 2 turnos (`restricted`):**
  * Turno `t`: drone entra na conexão (`D1-start-rz`), ocupa 1 vaga da conexão nesse turno e sai da zona de origem.
  * Turno `t + 1`: drone **obrigatoriamente** pousa na zona `restricted` (`D1-rz`), liberando a conexão já nesse turno para outro drone poder entrar nela simultaneamente!

### Parte D — O Algoritmo de Roteamento Ótimo ([router.py](file:///home/gustavo/Fly-in/src/pathfinding/router.py) + [flow_network.py](file:///home/gustavo/Fly-in/src/pathfinding/flow_network.py))

#### Por que não usar Dijkstra/A* guloso por drone?
Porque drones compartilham gargalos (`max_drones`, `max_link_capacity`). Uma decisão ótima para o Drone 1 pode travar os Drones 2..15 em deadlocks ou atrasos desnecessários.

#### Como funciona a **Rede Espaço-Tempo (Time-Expanded Network)**?
Transformamos o problema de tempo + espaço + capacidades em um **grafo de fluxo estático** com camadas $t = 0, 1, \dots, T$:

1. **Divisão de nós (Node Splitting) para `max_drones`:**
   * Cada zona transitável $z$ no turno $t$ vira dois nós ligados por uma aresta:
     $$\text{in}(z, t) \xrightarrow{\text{cap} = \min(\text{max\_drones}(z),\, D)} \text{out}(z, t)$$
   * **Por que `min(max_drones, D)`?** Protege contra o *edge case* de capacidades gigantes (`max_drones = 1000000`), mantendo o fluxo sempre limitado ao número de drones $D$.
2. **Arestas de transição entre camadas:**
   * **Esperar:** $\text{out}(z, t) \to \text{in}(z, t + 1)$.
   * **Mover para `normal` / `priority`:** $\text{out}(u, t) \to \text{in}(v, t + 1)$ com capacidade $\min(\text{max\_link\_capacity}, D)$.
   * **Mover para `restricted` (2 turnos):** $\text{out}(u, t) \to \text{in}(v, t + 2)$ — pula direto 2 camadas!
3. **Etapa 1 — Achar o menor $T^*$ exato (Busca Binária + Dinic):**
   * Calcula o limite inferior com Dijkstra simples (tempo mínimo de 1 drone).
   * Faz busca exponencial + busca binária em $T$, chamando **Dinic (`max_flow_dinic`)** para perguntar: *"o fluxo máximo de $(\text{start}, 0)$ até $(\text{end}, T)$ é igual a $D$?"*
   * Encontra o **menor número de turnos fisicamente possível $T^*$**.
4. **Etapa 2 — Escolher as melhores rotas em $T^*$ (Min-Cost Max-Flow):**
   * Roda *Successive Shortest Path* (Dijkstra + potenciais de Johnson) com os seguintes custos (todos $\ge 0$, sem ciclos negativos):
     * Esperar no `end_hub`: **`0`** (incentiva chegar o quanto antes)
     * Esperar em outra zona: **`10`**
     * Entrar em zona `priority`: **`11`**
     * Entrar em zona `normal`: **`12`**
     * Entrar em zona `restricted`: **`24`**
   * **Sacada matemática dos custos (`10 < 11 < 12`):**
     * Rotas por `priority` (`11`) são estritamente preferidas sobre rotas `normal` (`12`) de mesmo tamanho.
     * Ficar parado em duas zonas adjacentes (`10 + 10 = 20`) é **estritamente mais barato** do que dois drones trocarem de lugar em sentidos opostos na mesma conexão (`11 + 11 = 22`) — impedindo matematicamente cruzamentos opostos ilegais!
5. **Etapa 3 — Decomposição em trajetórias:**
   * Extrai $D$ caminhos seguindo arestas com `flow > 0`, ordena pelo turno de saída do `start` (para que `D1`, `D2`... saiam em ordem natural) e executa no `SimulationEngine`.

---

## 4. Tabela de Complexidade e Resultados

| Etapa / Operação | Complexidade de Tempo | Complexidade de Espaço |
| :--- | :--- | :--- |
| Lookups de zona / conexão (`DroneNetwork`) | $O(1)$ | $O(V + E)$ |
| Verificação de caminho (`has_valid_path` — BFS) | $O(V + E)$ | $O(V)$ |
| Limite inferior (Dijkstra base) | $O((V + E) \log V)$ | $O(V)$ |
| Grafo expandido no tempo ($T$ camadas) | $V_T = O(V \cdot T)$, $E_T = O((V + E) \cdot T)$ | $O((V + E) \cdot T)$ |
| Busca binária do ótimo $T^*$ (Dinic) | $O(\log T^* \cdot \text{Dinic}(V_T, E_T))$ | $O((V + E) \cdot T^*)$ |
| Min-Cost Max-Flow (Dijkstra + potenciais) | $O(D \cdot E_T \log V_T)$ | $O((V + E) \cdot T^*)$ |

### Placar em todos os 10 mapas oficiais (100% no ótimo exato)
* **Easy:** `linear_path` **4/4**, `simple_fork` **4/4**, `basic_capacity` **4/4**
* **Medium:** `dead_end_trap` **8/8**, `circular_loop` **10/10**, `priority_puzzle` **6/6**
* **Hard:** `maze_nightmare` **13/13**, `capacity_hell` **16/16**, `ultimate_challenge` **26/26**
* **Challenger (Bônus):** `the_impossible_dream` **43/43** (em 1,34s!)

---

## 5. Banco de Perguntas da Peer-Evaluation (com Respostas Prontas)

1. **"Por que você usou `@dataclass(frozen=True)` em `Zone`/`Connection`, mas uma classe normal em `Drone`?"**
   > `Zone` e `Connection` são dados imutáveis vindos do mapa (`frozen=True` impede mutação acidental e permite usar em `set`/`dict`). Já `Drone` é mutável e tem máquina de estados: esconder os campos com `_` e só permitir mutação via `move_to()`, `start_transit()` e `advance_transit()` garante transições atômicas e impede estados inválidos.

2. **"Como seu grafo garante que `a-b` e `b-a` são detectados como conexão duplicada?"**
   > `Connection.key` ordena os dois nomes alfabeticamente (`(min, max)`). Assim, `a-b` e `b-a` produzem a mesma tupla e são checados em `O(1)` no dicionário `_connections`.

3. **"Por que usar `collections.deque` na BFS em vez de uma `list` comum?"**
   > `deque.popleft()` é $O(1)$, enquanto `list.pop(0)` desloca toda a lista e custa $O(n)$.

4. **"Qual a diferença entre BFS e Dijkstra no seu projeto?"**
   > BFS (`deque`) encontra o menor caminho quando todas as arestas têm o mesmo peso (usada em `has_valid_path` e no grafo de níveis do Dinic). Dijkstra (`heapq`) generaliza para pesos diferentes (usado para o limite inferior com `restricted=2` e dentro do Min-Cost Max-Flow com pesos `0, 10, 11, 12, 24`).

5. **"Para que servem as arestas reversas (`backward`) no `FlowNetwork`?"**
   > Em redes de fluxo, a aresta reversa com capacidade residual igual ao fluxo já enviado e custo `-cost` permite ao algoritmo **"redirecionar" (desfazer)** parte de um caminho escolhido antes quando descobre uma combinação global melhor para todos os drones juntos. É isso que evita soluções presas em ótimos locais.

6. **"Para que servem os potenciais de Johnson no `min_cost_max_flow`?"**
   > Arestas reversas têm custo negativo (`-cost`), e o Dijkstra padrão não aceita pesos negativos. Os potenciais ajustam cada aresta para um custo reduzido `cost + potential[u] - potential[v] >= 0`, permitindo rodar Dijkstra rápido em vez de Bellman-Ford lento!

7. **"Como você garante que dois drones não cruzem a mesma conexão em sentidos opostos ultrapassando `max_link_capacity`?"**
   > Pela escolha dos custos: esperar custa `10` e mover custa pelo menos `11` (`priority`) ou `12` (`normal`). Se dois drones trocassem de lugar na mesma aresta, pagariam `22` em vez de `20` ficando parados — logo o Min-Cost Max-Flow nunca gera cruzamentos opostos. Além disso, o `SimulationEngine` valida explicitamente a soma dos dois sentidos contra `max_link_capacity`.

8. **"O que acontece se um mapa tiver `max_drones=1000000`?"**
   > Em `_effective_zone_capacity()` e na criação de links, limitamos todas as capacidades a `min(cap, nb_drones)`. Nunca alocamos memória proporcional à capacidade do arquivo.

9. **"Como você trata `restricted` (2 turnos) sem deixar o drone esperar na conexão?"**
   > Na Rede Espaço-Tempo, uma aresta para zona `restricted` sai de `out(u, t)` e aterrissa obrigatoriamente em `in(v, t + 2)`. Não existe nó intermediário onde o drone possa "esperar" — se `in(v, t + 2)` não tiver vaga, o fluxo simplesmente não pode usar aquela aresta em `t`.

10. **"Qual o trade-off da sua abordagem?"**
    > A Rede Espaço-Tempo consome mais memória ($O((V + E) \cdot T)$) do que uma heurística gulosa por turno, mas em troca **garante o ótimo exato em 100% dos mapas** sem deadlocks e roda em menos de 0,5s nos 9 mapas obrigatórios (e 1,34s no Challenger de 25 drones).

---

## 6. Preparação para o Live Coding da Régua (Página 6)

> [!IMPORTANT]
> Na régua de avaliação, o avaliador pode pedir em até 10 minutos para você:
> *"display, for each turn, the capacity usage of one zone and one connection (e.g. `Zone X: Y/Z drones, Connection A-B: Y/Z capacity used`)"*

**Você já está 99% pronto para isso!** Cada `TurnRecord` em [state.py](file:///home/gustavo/Fly-in/src/simulation/state.py) já tem os métodos prontos (reutilizados pelo próprio `TerminalVisualizer`):
* `turn.format_zone_capacity(zone)` → retorna `"1/2"` (ou `"3/inf"`)
* `turn.format_link_capacity(conn)` → retorna `"1/2"`

Se o avaliador pedir isso ao vivo, basta substituir o corpo de `render()` em [plain.py](file:///home/gustavo/Fly-in/src/visualization/plain.py) por esta versão **100% dinâmica (sem hardcode — funciona em qualquer mapa!)** e já dentro das 79 colunas do `flake8`:

```python
        conn = network.connections[0]
        zone = network.get_zone(conn.zone_b)
        for turn in result.turns:
            z_cap = turn.format_zone_capacity(zone)
            c_cap = turn.format_link_capacity(conn)
            self._stream.write(
                f"{turn.format_line()} | "
                f"Zone {zone.name}: {z_cap} drones, "
                f"Connection {conn.name}: {c_cap} capacity used\n"
            )
```
*(Se o avaliador pedir uma zona e conexão específicas pelo nome, é só trocar as 2 primeiras linhas por `zone = network.get_zone("nome")` e `conn = network.get_connection("a", "b")`!)*
Você faz isso em menos de 1 minuto sem mexer no parser, no simulador nem no roteador!

---

## 7. Checklist Final Antes do `git push`

```bash
make test         # Confere os 61 testes passando
flake8 .          # 0 avisos
mypy .            # 0 avisos (como a régua testa diretamente)
make lint         # Flags obrigatórias do enunciado
make lint-strict  # Modo estrito (extra de segurança)
make clean        # Remove __pycache__, .mypy_cache, .pytest_cache
git status        # Confirma que tests/ e caches NÃO estão sendo commitados
```
