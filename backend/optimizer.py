import requests
import datetime
from typing import List, Dict, Any, Tuple
from ortools.constraint_solver import routing_enums_pb2
from ortools.constraint_solver import pywrapcp
from config import LOCAL_OSRM_URL, FALLBACK_OSRM_URL, WAREHOUSE_LAT, WAREHOUSE_LON

def get_osrm_matrices(coords: List[Tuple[float, float]]) -> Tuple[List[List[float]], List[List[float]]]:
    """
    Fetches the distance (meters) and duration (seconds) matrices from OSRM.
    coords is a list of tuples: (latitude, longitude).
    """
    # OSRM expects: longitude,latitude separated by semicolons
    coords_str = ";".join([f"{lon},{lat}" for lat, lon in coords])
    path = f"/table/v1/driving/{coords_str}?annotations=distance,duration"
    
    # Try local OSRM first
    url = f"{LOCAL_OSRM_URL}{path}"
    try:
        print(f"Querying local OSRM: {url}")
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        data = response.json()
        return data["distances"], data["durations"]
    except Exception as local_err:
        print(f"Local OSRM query failed ({local_err}). Trying public OSRM fallback...")
        # Try fallback public OSRM
        fallback_url = f"{FALLBACK_OSRM_URL}{path}"
        try:
            print(f"Querying public OSRM fallback: {fallback_url}")
            response = requests.get(fallback_url, timeout=15)
            response.raise_for_status()
            data = response.json()
            return data["distances"], data["durations"]
        except Exception as fallback_err:
            print(f"Public OSRM query failed: {fallback_err}")
            raise Exception("Failed to fetch distance matrix from both local and public OSRM servers.")

def solve_tsp(distance_matrix: List[List[float]]) -> List[int]:
    """
    Solves the TSP with fixed start/end at Node 0.
    Returns the sequence of node indices.
    """
    num_locations = len(distance_matrix)
    if num_locations <= 1:
        return [0]
    if num_locations == 2:
        return [0, 1, 0]

    # Create the routing index manager: num_locations, num_vehicles=1, depot=0
    manager = pywrapcp.RoutingIndexManager(num_locations, 1, 0)
    routing = pywrapcp.RoutingModel(manager)

    # Create and register a transit callback
    def distance_callback(from_index, to_index):
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        return int(distance_matrix[from_node][to_node])

    transit_callback_index = routing.RegisterTransitCallback(distance_callback)

    # Set cost of each arc (optimize distance)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

    # Set first solution heuristic
    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    search_parameters.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )

    # Solve the problem
    solution = routing.SolveWithParameters(search_parameters)

    # Return solution route
    if solution:
        index = routing.Start(0)
        route = []
        while not routing.IsEnd(index):
            route.append(manager.IndexToNode(index))
            index = solution.Value(routing.NextVar(index))
        route.append(manager.IndexToNode(index))
        return route
    else:
        print("Warning: TSP solver could not find a solution. Returning default sequential order.")
        return list(range(num_locations)) + [0]

def optimize_route(stops: List[Dict[str, Any]], service_time_mins: int = 10) -> List[Dict[str, Any]]:
    """
    Optimizes a route starting and ending at Bommasandra Warehouse (Node 0).
    stops: List of dictionaries, each containing:
           'customer_name', 'mobile_number', 'address', 'pin_code', 'latitude', 'longitude', etc.
    """
    # Prepare complete coordinate list (Depot + Stops)
    coords = [(WAREHOUSE_LAT, WAREHOUSE_LON)]
    for stop in stops:
        coords.append((stop["latitude"], stop["longitude"]))
        
    # Get OSRM matrices
    distance_matrix, duration_matrix = get_osrm_matrices(coords)
    
    # Solve TSP
    optimized_sequence = solve_tsp(distance_matrix)
    
    # Compute cumulative metrics and ETAs
    start_time = datetime.datetime.combine(datetime.date.today(), datetime.time(9, 0)) # Start at 09:00 AM
    current_time = start_time
    
    cumulative_distance_m = 0.0
    cumulative_duration_s = 0.0
    
    optimized_stops = []
    
    # Build the optimized stop sequence list
    for idx, sequence_node in enumerate(optimized_sequence):
        # Determine node details
        if sequence_node == 0:
            stop_details = {
                "sequence_number": idx,
                "customer_name": "Warehouse (Bommasandra)",
                "mobile_number": "-",
                "address": "Bommasandra Industrial Area, Bengaluru",
                "pin_code": "560099",
                "latitude": WAREHOUSE_LAT,
                "longitude": WAREHOUSE_LON,
                "is_warehouse": True,
                "invoice_number": "-"
            }
        else:
            stop_details = dict(stops[sequence_node - 1])
            stop_details["sequence_number"] = idx
            stop_details["is_warehouse"] = False
            
        # Add transit metrics from previous node
        if idx > 0:
            prev_node = optimized_sequence[idx - 1]
            segment_distance = distance_matrix[prev_node][sequence_node]
            segment_duration = duration_matrix[prev_node][sequence_node]
            
            cumulative_distance_m += segment_distance
            cumulative_duration_s += segment_duration
            
            # Update ETA
            current_time += datetime.timedelta(seconds=segment_duration)
            
        # Set ETA and cumulative stats
        stop_details["cumulative_distance_km"] = round(cumulative_distance_m / 1000.0, 2)
        stop_details["cumulative_duration_min"] = round(cumulative_duration_s / 60.0, 2)
        stop_details["eta"] = current_time.strftime("%I:%M %p")
        
        # Add stop to result list
        optimized_stops.append(stop_details)
        
        # If customer stop, add delivery service time
        if sequence_node != 0:
            current_time += datetime.timedelta(minutes=service_time_mins)
            cumulative_duration_s += service_time_mins * 60
            
    return optimized_stops
