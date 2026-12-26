#!/usr/bin/env python3
"""
Read CSV data from clipboard and save it to a CSV file.
Optionally add body parts and import to database with user confirmation.
"""

import argparse
import csv
import sqlite3
import sys
from pathlib import Path
from datetime import datetime
from io import StringIO


def get_clipboard_content():
    """Get text content from clipboard."""
    try:
        import pyperclip
        return pyperclip.paste()
    except ImportError:
        print("Error: pyperclip module not found.")
        print("Install it with: pip install pyperclip")
        sys.exit(1)
    except Exception as e:
        print(f"Error reading from clipboard: {e}")
        sys.exit(1)


def clipboard_to_csv(output_file=None, show_preview=False):
    """
    Read CSV data from clipboard and save to a file.

    Args:
        output_file: Path to output CSV file. If None, generates a filename with timestamp.
        show_preview: If True, shows first few lines before saving.

    Returns:
        Path to the created CSV file
    """
    # Get clipboard content
    clipboard_text = get_clipboard_content()

    if not clipboard_text or not clipboard_text.strip():
        print("Error: Clipboard is empty")
        return None

    # Show preview if requested
    if show_preview:
        import csv
        from io import StringIO

        lines = clipboard_text.strip().split('\n')
        preview_count = min(16, len(lines))  # Header + 15 data rows
        preview_lines = lines[:preview_count]

        print("Preview of clipboard content:")
        print()

        # Parse CSV to align columns
        try:
            csv_reader = csv.reader(StringIO('\n'.join(preview_lines)))
            rows = list(csv_reader)

            if rows:
                # Calculate column widths
                col_widths = [0] * len(rows[0])
                for row in rows:
                    for i, cell in enumerate(row):
                        if i < len(col_widths):
                            col_widths[i] = max(col_widths[i], len(cell))

                # Print aligned rows
                for i, row in enumerate(rows):
                    formatted_cells = []
                    for j, cell in enumerate(row):
                        if j < len(col_widths):
                            formatted_cells.append(cell.ljust(col_widths[j]))
                    print('  '.join(formatted_cells))

                    # Print separator after header
                    if i == 0:
                        print('-' * (sum(col_widths) + 2 * (len(col_widths) - 1)))

                if len(lines) > preview_count:
                    print(f"\n... and {len(lines) - preview_count} more rows")
        except Exception as e:
            # Fallback to simple line-by-line display
            for line in preview_lines:
                print(line)
            if len(lines) > preview_count:
                print(f"... and {len(lines) - preview_count} more lines")

        print()
        print(f"Total rows: {len(lines) - 1} (excluding header)")
        print()

    # Generate output filename if not provided
    if output_file is None:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file = f"workout_data_{timestamp}.csv"

    output_path = Path(output_file)

    # Check if file already exists
    if output_path.exists():
        response = input(f"File {output_path} already exists. Overwrite? (y/n): ")
        if response.lower() != 'y':
            print("Operation cancelled")
            return None

    # Write to file
    try:
        with open(output_path, 'w', encoding='utf-8', newline='') as f:
            # Ensure content ends with newline
            content = clipboard_text.strip() + '\n'
            f.write(content)

        print(f"Success! CSV data saved to: {output_path}")

        # Count lines (minus header)
        line_count = len(clipboard_text.strip().split('\n')) - 1
        print(f"Saved {line_count} data rows")

        return output_path

    except Exception as e:
        print(f"Error writing to file: {e}")
        return None


def get_body_part_lookup(db_path):
    """
    Create a lookup dictionary mapping exercise names to body parts from the database.
    Uses the first occurrence of each exercise name found.
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Query to get unique exercise names and their body parts (first occurrence)
    query = """
    SELECT exercise_name, body_part
    FROM exercises
    GROUP BY exercise_name
    ORDER BY id
    """

    cursor.execute(query)
    results = cursor.fetchall()
    conn.close()

    # Create lookup dictionary
    lookup = {}
    for exercise_name, body_part in results:
        if exercise_name not in lookup:  # Use first occurrence only
            lookup[exercise_name] = body_part

    return lookup


def add_body_part_to_csv(csv_path, db_path):
    """
    Add body_part column to CSV file between date_completed and exercise_name.
    Modifies the file in place.
    Returns tuple: (success, body_part_lookup, unknown_exercises)
    """
    # Get body part lookup from database
    body_part_lookup = get_body_part_lookup(db_path)

    # Read the original CSV
    with open(csv_path, 'r', newline='', encoding='utf-8-sig') as infile:
        reader = csv.reader(infile)
        header = next(reader)
        rows = list(reader)

    # Find the index of date_completed and exercise_name
    try:
        date_idx = header.index('date_completed')
        exercise_idx = header.index('exercise_name')
    except ValueError as e:
        print(f"Error: Required column not found in CSV: {e}")
        return False, body_part_lookup, set()

    # Create new header with body_part inserted after date_completed
    new_header = header.copy()
    new_header.insert(date_idx + 1, 'body_part')

    # Process data rows
    new_rows = []
    unknown_exercises = set()
    found_count = 0

    for row in rows:
        if len(row) <= exercise_idx:
            continue

        exercise_name = row[exercise_idx]

        # Look up body part
        body_part = body_part_lookup.get(exercise_name, 'Unknown')
        if body_part != 'Unknown':
            found_count += 1
        else:
            unknown_exercises.add(exercise_name)

        # Insert body_part after date_completed
        new_row = row.copy()
        new_row.insert(date_idx + 1, body_part)
        new_rows.append(new_row)

    # Write back to the same file
    with open(csv_path, 'w', newline='', encoding='utf-8') as outfile:
        writer = csv.writer(outfile)
        writer.writerow(new_header)
        writer.writerows(new_rows)

    print(f"Processed {len(new_rows)} rows")
    print(f"Found body parts for {found_count} exercises")

    if unknown_exercises:
        print(f"Unknown body parts: {len(unknown_exercises)}")
        print("\nExercises not found in database:")
        for exercise in sorted(unknown_exercises):
            print(f"  - {exercise}")
        print()

    return True, body_part_lookup, unknown_exercises


def display_exercises_table(csv_path):
    """Display exercises from CSV in a formatted table."""
    with open(csv_path, 'r', newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    if not rows:
        print("No exercises to display")
        return

    print("\nExercises to be imported:")
    print("=" * 120)
    print()

    # Define columns to display
    display_columns = [
        'date_completed', 'body_part', 'exercise_name', 'laterality', 'sets',
        'weight_left', 'weight_right', 'reps_left', 'reps_right'
    ]

    # Calculate column widths
    col_widths = {col: len(col) for col in display_columns}
    for row in rows:
        for col in display_columns:
            if col in row:
                col_widths[col] = max(col_widths[col], len(str(row[col])))

    # Print header with better formatting
    header_parts = []
    for col in display_columns:
        # Make header more readable
        header_name = col.replace('_', ' ').title()
        if col.startswith('weight_'):
            header_name = 'Wt ' + header_name.split()[-1]
        elif col.startswith('reps_'):
            header_name = 'Reps ' + header_name.split()[-1]
        header_parts.append(header_name.ljust(col_widths[col]))
    print('  '.join(header_parts))
    print('-' * (sum(col_widths.values()) + 2 * (len(display_columns) - 1)))

    # Print rows
    for row in rows:
        row_parts = []
        for col in display_columns:
            value = row.get(col, '')
            row_parts.append(str(value).ljust(col_widths[col]))
        print('  '.join(row_parts))

    print()
    print(f"Total: {len(rows)} exercises")
    print()


def main():
    parser = argparse.ArgumentParser(
        description='Read CSV data from clipboard, add body parts, and optionally import to database',
        epilog='Example: python clipboard_to_db.py --database exercise_log.db'
    )
    parser.add_argument(
        '-o', '--output',
        help='Output CSV filename (default: auto-generated with timestamp)'
    )
    parser.add_argument(
        '-p', '--preview',
        action='store_true',
        help='Show preview of clipboard content before saving'
    )
    parser.add_argument(
        '--database',
        default='exercise_log.db',
        help='Database path (default: exercise_log.db)'
    )

    args = parser.parse_args()

    db_path = Path(args.database)
    if not db_path.exists():
        print(f"Error: Database file {db_path} not found")
        print("Please create the database first using: python exercise_database.py init")
        return 1

    # Create CSV from clipboard
    csv_path = clipboard_to_csv(args.output, args.preview)

    if csv_path is None:
        return 1

    # Always add body parts from database
    print(f"\nAdding body parts from database: {db_path}")
    success, body_part_lookup, unknown_exercises = add_body_part_to_csv(csv_path, db_path)

    if not success:
        print("Failed to add body parts")
        return 1

    if unknown_exercises:
        print("Warning: Some exercises were not found in the database and marked as 'Unknown'")
        print("You may want to manually update these before importing.")
        print()

    # Display the exercises to the user
    display_exercises_table(csv_path)

    # Ask for confirmation before importing
    response = input("Do you want to import these exercises to the database? (y/n): ")
    if response.lower() != 'y':
        print(f"Import cancelled. CSV saved to: {csv_path}")
        return 0

    # Import to database
    try:
        from import_csv_to_db import import_csv_to_database

        print(f"\nImporting to database: {db_path}")
        imported, skipped, errors = import_csv_to_database(
            csv_path,
            db_path,
            skip_duplicates=True
        )

        print(f"\nImport complete:")
        print(f"  Imported: {imported} rows")
        print(f"  Skipped:  {skipped} rows (duplicates)")
        print(f"  Errors:   {errors} rows")

        if errors > 0:
            return 1

    except ImportError:
        print("\nError: Could not import to database (import_csv_to_db module not found)")
        return 1
    except Exception as e:
        print(f"\nError importing to database: {e}")
        return 1

    return 0


if __name__ == '__main__':
    sys.exit(main())
