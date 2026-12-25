"""Implementasi Algoritma Dijkstra dari nol menggunakan min-heap (heapq).

Modul ini digunakan untuk mencari rute terpendek berdasarkan bobot edge
(misalnya panjang jalan dalam meter pada graf jalan OpenStreetMap/OSMnx).
"""

import heapq
import time


def _get_min_weight(graph, u, v, weight="length"):
    """Mengambil bobot terkecil dari edge yang menghubungkan node u ke node v.

    Fungsi ini aman digunakan untuk:
    - MultiDiGraph / MultiGraph (misalnya hasil OSMnx yang dapat memiliki
      beberapa edge paralel antar dua node yang sama).
    - DiGraph / Graph biasa (hanya satu edge antar pasangan node).

    Parameter:
        graph: Objek graf NetworkX (Graph, DiGraph, MultiGraph, atau MultiDiGraph).
        u: Node asal.
        v: Node tujuan (tetangga dari u).
        weight (str): Nama atribut bobot pada edge (default: "length").

    Return:
        float: Nilai bobot terkecil antar node u dan v.

    Raises:
        KeyError: Jika tidak terdapat edge dari u ke v.
    """
    edge_data = graph.get_edge_data(u, v)
    if edge_data is None:
        raise KeyError(f"Tidak ada edge dari node {u} ke node {v}.")

    if graph.is_multigraph():
        # Pada MultiGraph/MultiDiGraph, edge_data berbentuk {key: {atribut: nilai}}
        # Ambil bobot minimum di antara semua edge paralel.
        weights = []
        for attrs in edge_data.values():
            val = attrs.get(weight, 1.0)
            weights.append(1.0 if val is None else float(val))
        return min(weights)

    # Pada Graph/DiGraph biasa, edge_data langsung berbentuk {atribut: nilai}
    val = edge_data.get(weight, 1.0)
    return 1.0 if val is None else float(val)


def dijkstra(graph, start, end, weight="length"):
    """Mencari rute terpendek dari node `start` ke `end` menggunakan Algoritma Dijkstra.

    Algoritma ini menggunakan struktur data priority queue (min-heap) dari modul
    `heapq` dan menerapkan penghentian dini (early exit) segera setelah node tujuan
    dipastikan memiliki jarak terpendek final.

    Kompleksitas:
        - Waktu: O((V + E) log V), dengan V adalah jumlah simpul (node) dan E adalah
          jumlah sisi (edge) yang dieksplorasi.
        - Ruang: O(V), untuk menyimpan jarak minimum, tabel predecessor, himpunan
          node yang telah dikunjungi, dan antrean prioritas.

    Parameter:
        graph: Objek graf NetworkX berbobot non-negatif.
        start: Node awal pencarian.
        end: Node tujuan pencarian.
        weight (str): Nama atribut bobot edge yang diminimalkan (default: "length").

    Return:
        dict: Hasil pencarian rute dengan kunci:
            - "algorithm" (str): Nama algoritma ("Dijkstra").
            - "path" (list): Daftar node dari start ke end (kosong jika tidak terhubung).
            - "distance_m" (float): Total jarak terpendek dalam meter (inf jika tidak terhubung).
            - "hops" (int): Jumlah segmen/edge yang dilalui pada path.
            - "nodes_visited" (int): Jumlah node yang telah dikunjungi/difinalisasi.
            - "time_ms" (float): Waktu eksekusi dalam milidetik.

    Raises:
        ValueError: Jika node start/end tidak ada di graf atau ditemukan bobot negatif.
    """
    if start not in graph:
        raise ValueError(f"Node asal '{start}' tidak ditemukan pada graf.")
    if end not in graph:
        raise ValueError(f"Node tujuan '{end}' tidak ditemukan pada graf.")

    start_time = time.perf_counter()

    # Jarak terpendek sementara dari start ke setiap node yang ditemukan
    distances = {start: 0.0}
    # Menyimpan node sebelumnya untuk merekonstruksi jalur terpendek
    predecessors = {}
    # Himpunan node yang jarak terpendeknya sudah final (visited)
    visited = set()

    # Priority queue (min-heap) berisi tuple (jarak_kumulatif, counter, node)
    # Counter dipakai sebagai tie-breaker agar aman untuk berbagai tipe ID node
    counter = 0
    priority_queue = [(0.0, counter, start)]

    while priority_queue:
        current_dist, _, current_node = heapq.heappop(priority_queue)

        # Lewati entri lama (stale) di heap jika node sudah difinalisasi
        if current_node in visited:
            continue

        # Tandai node sebagai final/visited
        visited.add(current_node)

        # Early exit: hentikan pencarian begitu node tujuan sudah final
        if current_node == end:
            break

        # Proses relaksasi untuk setiap tetangga dari current_node
        for neighbor in graph.neighbors(current_node):
            edge_weight = _get_min_weight(graph, current_node, neighbor, weight=weight)

            # Algoritma Dijkstra tidak valid untuk graf dengan bobot negatif
            if edge_weight < 0:
                raise ValueError(
                    f"Bobot negatif terdeteksi pada edge ({current_node} -> {neighbor}): "
                    f"{edge_weight}. Algoritma Dijkstra hanya mendukung bobot non-negatif."
                )

            if neighbor in visited:
                continue

            new_dist = current_dist + edge_weight

            # Jika ditemukan jalur yang lebih pendek, perbarui jarak dan masukkan ke heap
            if new_dist < distances.get(neighbor, float("inf")):
                distances[neighbor] = new_dist
                predecessors[neighbor] = current_node
                counter += 1
                heapq.heappush(priority_queue, (new_dist, counter, neighbor))

    # Rekonstruksi jalur dari end kembali ke start jika tujuan tercapai
    if end in visited:
        path = []
        node = end
        while node is not None:
            path.append(node)
            node = predecessors.get(node)
        path.reverse()

        distance_m = float(distances[end])
        hops = len(path) - 1
    else:
        path = []
        distance_m = float("inf")
        hops = 0

    time_ms = (time.perf_counter() - start_time) * 1000.0

    return {
        "algorithm": "Dijkstra",
        "path": path,
        "distance_m": distance_m,
        "hops": hops,
        "nodes_visited": len(visited),
        "time_ms": time_ms,
    }
