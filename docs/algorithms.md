# Algorithm catalog

Choose a sort in the Single Visualizer sidebar. For a first comparison, try Bubble Sort and Insertion Sort on **Nearly sorted** input, then switch to **Reverse sorted** and watch how the number of swaps and writes changes.

The table uses the sidebar names and the average-time bounds shown by the app. **Stable** describes whether equal keys retain their relative order in the algorithm. **In-place** refers to the sort itself. PySort stores a step history for playback in every case.

| Algorithm | Average time shown | Stable | In-place | What to watch |
| --- | --- | --- | --- | --- |
| Bubble Sort | O(n²) | Yes | Yes | Neighbors swap until a pass makes no swaps. |
| Cocktail Shaker Sort | O(n²) | Yes | Yes | The scan changes direction after each pass. |
| Comb Sort | O(n²) | No | Yes | The gap between compared bars shrinks to one. |
| Heap Sort | O(n log n) | No | Yes | The root of the max-heap moves to the end of the unsorted range. |
| Insertion Sort | O(n²) | Yes | Yes | Larger values shift right to make room for the highlighted key. |
| Merge Sort | O(n log n) | Yes | No | Neighboring runs merge bottom-up, doubling the run width per pass. |
| Quick Sort | O(n log n) | No | Yes | A median-of-three pivot splits the array into partitions. |
| Selection Sort | O(n²) | No | Yes | Each scan tracks the smallest remaining value and moves it into position. |
| Shell Sort | O(n²) | No | Yes | Gapped insertion passes halve the gap until it reaches one. |
| Bucket Sort | O(n + k) | Yes | No | Values are grouped into buckets, sorted within each bucket, then written back. |
| Counting Sort | O(n + k) | No¹ | No | Counts determine the output positions. A wide value range triggers a fallback to Python’s sort. |
| Radix Sort LSD | O(d(n + k)) | Yes | No | Watch the ones digit, then the tens digit, as each pass rewrites the bars. |
| Timsort Trace | O(n log n) | Yes | No | Insertion sort orders blocks of up to 32 values. Larger inputs show merges between blocks. |

Here `n` is the input length. For Bucket Sort, `k` is the number of buckets and the average assumes well-distributed values. For Counting Sort, `k` is the integer range. For Radix Sort, `d` is the number of digit passes and `k` is the radix (10).

¹ The Details pane labels Counting Sort stable. Its counting pass visits the input in reverse and fills each key’s positions from left to right. That reverses ties, which look identical in an integer trace. [Counting Sort implementation](../src/app/algos/counting.py)

PySort counts the comparisons that a run shows. Those inside Python’s own sort are not among them: Bucket Sort uses it for each bucket, and Counting Sort uses it for a wide value range.

[Algorithm implementations](../src/app/algos/) · [Screenshots of four runs](gallery.md#four-sorts-on-the-same-input)
