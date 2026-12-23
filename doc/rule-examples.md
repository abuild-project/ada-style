# Ada Style rule examples

Each pair shows a finding and an accepted layout for the named rule.
Some examples show only the relevant part of a source file. The two
block-gap examples assume a `--base` comparison that introduces the
missing separator.

## `with-layout`

**Finding**

```ada
with Ada.Streams, Ada.Text_IO;
```

**Accepted**

```ada
with Ada.Streams;
with Ada.Text_IO;
```

## `profile-opening`

**Finding**

```ada
procedure Copy
   (Source : Path;
    Target : Path);
```

**Accepted**

```ada
procedure Copy
  (Source : Path;
   Target : Path);
```

## `formal-layout`

**Finding**

```ada
procedure Copy
  (Source, Target : Path);
```

**Accepted**

```ada
procedure Copy
  (Source : Path;
   Target : Path);
```

## `body-is`

**Finding**

```ada
procedure Reset is
begin
   null;
end Reset;
```

**Accepted**

```ada
procedure Reset
is
begin
   null;
end Reset;
```

## `package-is`

**Finding**

```ada
package Storage
is
end Storage;
```

**Accepted**

```ada
package Storage is
end Storage;
```

## `named-actual-layout`

**Finding**

```ada
Open
  (Path => Location, Mode => Read_Only,
   Create => False);
```

**Accepted**

```ada
Open
  (Path   => Location,
   Mode   => Read_Only,
   Create => False);
```

## `arrow-alignment`

### Named arguments

**Finding**

```ada
Open
  (Path => Location,
   Mode => Read_Only,
   Create => False);
```

**Accepted**

```ada
Open
  (Path   => Location,
   Mode   => Read_Only,
   Create => False);
```

### Aggregate associations

#### Array aggregate

**Finding**

```ada
Labels : constant array (States.Outcome) of Unbounded_String :=
  (States.Current     => U ("up to date"),
   States.Need_Update => U ("need update"),
   States.Need_Rebuild => U ("need rebuild"));
```

**Accepted**

```ada
Labels : constant array (States.Outcome) of Unbounded_String :=
  (States.Current      => U ("up to date"),
   States.Need_Update  => U ("need update"),
   States.Need_Rebuild => U ("need rebuild"));
```

#### Record aggregate

**Finding**

```ada
Counts : constant Metrics :=
  (Done => 3,
   others =>
     0);
```

**Accepted**

```ada
Counts : constant Metrics :=
  (Done   => 3,
   others =>
     0);
```

## `colon-alignment`

Each parameter list or group of declarations has its own alignment.

**Finding**

```ada
procedure Copy
  (Source : Path;
   Destination : Path);

type Counts is record
   Done : Natural;
   Pending : Natural;
end record;

Workers : Natural;
Max_Workers : Positive;
```

**Accepted**

```ada
procedure Copy
  (Source      : Path;
   Destination : Path);

type Counts is record
   Done    : Natural;
   Pending : Natural;
end record;

Workers     : Natural;
Max_Workers : Positive;
```

## `subprogram-separator`

**Finding**

```ada
package body Storage is
   procedure Load
   is
   begin
      null;
   end Load;

   procedure Save
   is
   begin
      null;
   end Save;
end Storage;
```

**Accepted with the default separator width**

```ada
package body Storage is
   procedure Load
   is
   begin
      null;
   end Load;

   -------------------------------------------------------------------------

   procedure Save
   is
   begin
      null;
   end Save;
end Storage;
```

## `contract-comment`

**Finding**

```ada
function Pending return Natural;
```

**Accepted**

```ada
function Pending return Natural;
--  Return the number of queued requests.
```

## `contract-comment-gap`

**Finding**

```ada
function Pending return Natural;
--  Return the number of queued requests.
procedure Clear;
--  Discard the queued requests.
```

**Accepted**

```ada
function Pending return Natural;
--  Return the number of queued requests.

procedure Clear;
--  Discard the queued requests.
```

## `control-block-gap`

**Finding**

```ada
if not Verbose_Display then
   return;
end if;
if not Terminal_Active then
   UI.Hide_Cursor;
end if;
```

**Accepted**

```ada
if not Verbose_Display then
   return;
end if;

if not Terminal_Active then
   UI.Hide_Cursor;
end if;
```

## `declare-block-gap`

**Finding**

```ada
for Item of Results loop
   Accumulate (Item);
end loop;
declare
   Summary : constant String := Format (Counts);
begin
   Print (Summary);
end;
```

**Accepted**

```ada
for Item of Results loop
   Accumulate (Item);
end loop;

declare
   Summary : constant String := Format (Counts);
begin
   Print (Summary);
end;
```

## `final-newline`

`␊` marks a line feed, and `[EOF]` marks the end of the file.

**Finding**

```text
end Probe;[EOF]
```

**Accepted**

```text
end Probe;␊[EOF]
```
