using JLD2, LibPQ

# ===================== 配置 =====================
DB_CONN_STR = "host=localhost port=5432 dbname=traffic_db user=osmuser password=pass"
JLD2_FOLDER = "/root/Data_Platform/data/jldpath"

# ===================== 批量导入 =====================
function batch_import_trips()
    conn = LibPQ.Connection(DB_CONN_STR)
    
    try
        LibPQ.execute(conn, """
            DROP TABLE IF EXISTS trips;
            CREATE TABLE trips (
                file_name TEXT,
                lon TEXT,
                lat TEXT,
                tms TEXT,
                devid TEXT,
                roads TEXT,
                time TEXT,
                frac TEXT,
                route TEXT,
                route_heading TEXT,
                route_geom TEXT
            );
        """)
        println("✅ 数据表 trips 创建成功")
        println("🔍 开始批量读取文件夹：$JLD2_FOLDER\n")

        total_count = 0
        for file_name in readdir(JLD2_FOLDER)
            endswith(file_name, ".jld2") || continue
            
            file_path = joinpath(JLD2_FOLDER, file_name)
            println("========================================")
            println("📂 正在处理文件：$file_name")

            jldfile = jldopen(file_path, "r")
            trips = jldfile["trips"]
            close(jldfile)

            file_count = length(trips)
            println("✅ 读取完成，当前文件 $file_count 条数据")
            total_count += file_count

            for (i, trip) in enumerate(trips)
                data = (
                    file_name,
                    string(getproperty(trip, :lon)),
                    string(getproperty(trip, :lat)),
                    string(getproperty(trip, :tms)),
                    string(getproperty(trip, :devid)),
                    string(getproperty(trip, :roads)),
                    string(getproperty(trip, :time)),
                    string(getproperty(trip, :frac)),
                    string(getproperty(trip, :route)),
                    string(getproperty(trip, :route_heading)),
                    string(getproperty(trip, :route_geom))
                )

                LibPQ.execute(conn, """
                    INSERT INTO trips (file_name, lon, lat, tms, devid, roads, time, frac, route, route_heading, route_geom)
                    VALUES (\$1, \$2, \$3, \$4, \$5, \$6, \$7, \$8, \$9, \$10, \$11)
                """, data)

                i % 20000 == 0 && println("  → 已导入 $i 条数据")
            end

            println("✅ 文件 $file_name 导入完成！")
        end

        println("\n========================================")
        println("🎉 所有文件批量导入完成！")
        println("📊 总数据量：$total_count 条")

    catch e
        println("\n❌ 导入失败：")
        showerror(stdout, e)
    finally
        close(conn)
    end
end

batch_import_trips()
