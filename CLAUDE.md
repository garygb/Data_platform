# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Data preparation pipeline for taxi trajectory analysis and map matching, used in the Data Platform course at DaSE ECNU. The project processes GPS trajectory data from Harbin taxis and prepares training data for travel time prediction models based on the DeepGTT paper (WWW-19).

**Language:** Julia >= 1.0

## Common Commands

### Install Julia Dependencies
```bash
julia -e 'using Pkg; Pkg.add("HDF5"); Pkg.add("CSV"); Pkg.add("DataFrames"); Pkg.add("Distances"); Pkg.add("StatsBase"); Pkg.add("JSON"); Pkg.add("Lazy"); Pkg.add("JLD2"); Pkg.add("ArgParse"); Pkg.add("FileIO")'
```

### Run Map Matching Pipeline
```bash
cd julia
julia -p <num_cores> mapmatch.jl --inputpath ../data/h5path --outputpath ../data/jldpath
```

### Generate Training Data
```bash
cd julia
julia gentraindata.jl --inputpath ../data/jldpath --outputpath ../data/trainpath
```

## Data Pipeline Architecture

```
Raw GPS CSV → [import2hdf5.jl] → HDF5 (.h5) → [mapmatch.jl + Barefoot server] → JLD2 (.jld2) → [gentraindata.jl] → Training data
```

## Key Source Files

| File | Purpose |
|------|---------|
| `julia/Trip.jl` | Core `Trip` struct and operations (read, validate, transform, map-match) |
| `julia/mapmatch.jl` | Main executable: matches GPS trajectories to road network via Barefoot server |
| `julia/traindata.jl` | Training data generation from map-matched trips |
| `julia/gentraindata.jl` | CLI wrapper for training data generation |
| `julia/SpatialRegion.jl` | Geographic grid abstraction for traffic flow tensors |
| `julia/util.jl` | Coordinate transforms (GPS ↔ Web Mercator) and interpolation |
| `julia/h5util.jl` | HDF5 file utilities |
| `julia/parameters.jl` | Trip filtering constants (MAX_GAP_SECONDS, MIN_DURATION_MINUTES) |

## Infrastructure Dependencies

- **Barefoot Map Matching Server**: Java-based HMM map matcher on port 1234
- **Docker + PostgreSQL**: Map database server (see README.md for setup)
- **harbin.osm.pbf**: OpenStreetMap extract for Harbin road network

## Map Matching Server Connection

The map matcher connects to `localhost:1234` by default. To use a different server, modify line 203 in `julia/Trip.jl`:
```julia
clientside = connect("IP_address", 1234)
```

## Data Format

- **Input HDF5**: Each trip has `/trip/{i}/lon`, `/trip/{i}/lat`, `/trip/{i}/tms`, `/trip/{i}/devid`
- **Output JLD2**: Trip structs with added `roads`, `time`, `frac`, `route`, `route_heading`, `route_geom` fields from map matching

## Important Notes

- Map matching is computationally intensive and uses parallel processing (`pmap`)
- Trips are filtered by `isvalidtrip()` to exclude those with speeds > 35 m/s
- The `data/` directory is gitignored; download dataset separately from the link in README.md
