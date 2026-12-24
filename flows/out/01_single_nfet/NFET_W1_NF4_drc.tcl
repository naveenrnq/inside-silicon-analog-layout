
gds read /home/user/nv_alay/alayout/flows/out/01_single_nfet/NFET_W1_NF4.gds
load NFET_W1_NF4
select top cell
drc style drc(full)
drc check
drc catchup
set n [drc list count total]
puts "NV_DRC_COUNT $n"
foreach {msg boxes} [drc listall why] {
    set b [lindex $boxes 0]
    puts "NV_DRC_ERR [llength $boxes] | $msg | $b"
}

quit -noprompt
