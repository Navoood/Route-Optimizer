import datetime
from ortools.constraint_solver import routing_enums_pb2
from ortools.constraint_solver import pywrapcp
from routing import get_route

WAREHOUSE_LAT = 12.808481
WAREHOUSE_LON = 77.686739

def solve_tsp(distance_matrix: list[list[float]]) -> list[int]:
    """
    Solves TSP with a single vehicle starting and ending at Node 0.
    Returns the sequence of node indices.
    """
    num_locations = len(distance_matrix)
    if num_locations <= 1:
        return [0]
    if num_locations == 2:
        return [0, 1, 0]

    # Initialize manager and routing model (1 vehicle, depot = 0)
    manager = pywrapcp.RoutingIndexManager(num_locations, 1, 0)
    routing = pywrapcp.RoutingModel(manager)

    def distance_callback(from_index, to_index):
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        return int(distance_matrix[from_node][to_node])

    transit_callback_index = routing.RegisterTransitCallback(distance_callback)

    # Set optimization cost to distance
    routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

    # Set search parameters
    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    search_parameters.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION
    )
    search_parameters.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    search_parameters.time_limit.seconds = 15

    # Solve TSP
    solution = routing.SolveWithParameters(search_parameters)

    # Extract sequence
    if solution:
        index = routing.Start(0)
        route = []
        while not routing.IsEnd(index):
            route.append(manager.IndexToNode(index))
            index = solution.Value(routing.NextVar(index))
        route.append(manager.IndexToNode(index))
        return route
    else:
        print("OR-Tools failed to solve route, falling back to default order.")
        return list(range(num_locations)) + [0]

def optimize_route_details(stops: list[dict], progress_placeholder=None, force_fallback: bool = False) -> tuple[list[dict], list[list[float]]]:
    """
    Builds the distance matrix, optimizes the stop sequence, and generates:
    1. A detailed list of stops in sequence order with distance markers.
    2. A list of coordinates representing the snapped road-network polyline path.
    """
    # 1. Prepare Nodes list (Depot at index 0)
    nodes = [{
        "latitude": WAREHOUSE_LAT,
        "longitude": WAREHOUSE_LON,
        "customer_name": "Warehouse (Bommasandra)",
        "address": "Bommasandra Industrial Area, Bengaluru",
        "pin_code": "560099",
        "mobile_number": "-",
        "invoice_number": "-",
        "is_warehouse": True
    }]
    
    for s in stops:
        nodes.append({
            "latitude": s["latitude"],
            "longitude": s["longitude"],
            "customer_name": s["customer_name"],
            "address": s["address"],
            "pin_code": s["pin_code"],
            "mobile_number": s["mobile_number"],
            "invoice_number": s.get("invoice_number", "-"),
            "is_warehouse": False
        })
        
    num_nodes = len(nodes)
    distance_matrix = [[0] * num_nodes for _ in range(num_nodes)]
    geometry_segments = {}
    
    total_pairs = num_nodes * (num_nodes - 1)
    count = 0
    
    # 2. Build Distance matrix (rounded integer meters)
    for i in range(num_nodes):
        for j in range(num_nodes):
            if i == j:
                continue
            
            # Fetch offline road route (with database cache lookup)
            dist, _, geom = get_route(
                nodes[i]["latitude"], nodes[i]["longitude"],
                nodes[j]["latitude"], nodes[j]["longitude"],
                force_fallback=force_fallback
            )
            
            distance_matrix[i][j] = int(round(dist))
            geometry_segments[(i, j)] = geom
            
            count += 1
            if progress_placeholder:
                pct = int((count / total_pairs) * 100)
                progress_placeholder.text(f"Computing road network paths: {pct}% complete ({count}/{total_pairs} paths)")

    # Apply the "Free Return" Hack (Open-Loop Routing)
    for i in range(num_nodes):
        distance_matrix[i][0] = 0

    # 3. Solve the TSP Optimization
    optimized_sequence = solve_tsp(distance_matrix)
    
    # Drop the final return leg to Node 0 for open-loop routing
    if len(optimized_sequence) > 1 and optimized_sequence[-1] == 0:
        optimized_sequence = optimized_sequence[:-1]
    
    # 4. Calculate cumulative statistics
    cumulative_distance_m = 0.0
    
    optimized_stops = []
    full_route_path = []
    
    for idx, seq_node in enumerate(optimized_sequence):
        stop_details = dict(nodes[seq_node])
        stop_details["sequence_number"] = idx
        
        if idx > 0:
            prev_node = optimized_sequence[idx - 1]
            seg_dist = distance_matrix[prev_node][seq_node]
            
            cumulative_distance_m += seg_dist
            
            # Append road network coordinates
            path_coords = geometry_segments.get((prev_node, seq_node), [])
            # Format coordinates as flat list of [lat, lon] lists
            formatted_coords = [[float(c[0]), float(c[1])] for c in path_coords]
            full_route_path.extend(formatted_coords)
            
        stop_details["cumulative_distance_km"] = round(cumulative_distance_m / 1000.0, 2)
        
        optimized_stops.append(stop_details)
            
    return optimized_stops, full_route_path
